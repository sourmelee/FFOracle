#!/usr/bin/env python3
"""Check a game module (format module/1) and pack its tables into the form FFSeraph's neutral core reads. Stdlib only.

  python3 -B tools/module_check.py MODULE_FOLDER                 check: manifest, ruleset, tables, references, sources
  python3 -B tools/module_check.py MODULE_FOLDER --pack OUT.ffmd write the packed tables, read them back and compare
  python3 -B tools/module_check.py MODULE_FOLDER --card OUT.txt  write the card FFSeraph reads (ffseraph-game.txt)
  python3 -B tools/module_check.py MODULE_FOLDER --pack-maps     write maps/NAME.map beside every maps/NAME.json
  python3 -B tools/module_check.py --read-map FILE.map           read a packed map; every byte must be accounted for
  python3 -B tools/module_check.py --read FILE.ffmd              read packed tables; every byte must belong to exactly one part
  python3 -B tools/module_check.py --self-test                   the example of docs/modules/example and made-up wrong ones

A check covers the doors between providers (what one needs another of the ruleset must offer), one scale in a ruleset, and the
module's own folders and file names (nothing in the form of Final Fantasy Dimensions' file names).

Format and reasons: docs/modules/format.md. Slots and providers: data/module_providers.json. Read-only on its inputs.
"""
import argparse
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROVIDERS = os.path.join(HERE, '..', 'data', 'module_providers.json')
EXAMPLE = os.path.join(HERE, '..', 'docs', 'modules', 'example')
FORMAT = 'module/1'
MAGIC, VERSION = b'FFMD', 1
MAP_MAGIC, MAP_VERSION = b'FFMP', 1
FACINGS = ['up', 'down', 'left', 'right']                   # the field's own order of directions
#: a square of a map, as its sign and as its byte in a packed map: free, blocked, open whatever the sides say, or open on some of its four sides only
#: (a hex digit 0 to e: 1 up, 2 down, 4 left, 8 right, the field's own order of directions; all four open is '.')
WALLS = {'.': 0, '#': 1, '+': 2, **{'%x' % v: 16 + v for v in range(15)}}
SIGNS = {v: k for k, v in WALLS.items()}
#: whole numbers: name -> (struct letter, bytes, least, most)
NUMBERS = {'u8': ('B', 1, 0, 255), 'i8': ('b', 1, -128, 127), 'u16': ('H', 2, 0, 65535), 'i16': ('h', 2, -32768, 32767),
           'u32': ('I', 4, 0, 2 ** 32 - 1), 'i32': ('i', 4, -2 ** 31, 2 ** 31 - 1)}
#: kinds of column in the packed form
KINDS = ['u8', 'i8', 'u16', 'i16', 'u32', 'i32', 'text', 'ref', 'list']
NOBODY = 0xFFFF                                             # a ref that names no row
ID = re.compile(r'^[a-z0-9][a-z0-9-]{1,62}$')
NAME = re.compile(r'^[a-z][a-z0-9_]{0,47}$')
FILE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,62}\.[a-z0-9]{1,8}$')  # a file of a module: small letters, digits, _ and -, one ending
#: names in the form of Final Fantasy Dimensions' own files; a module never uses them (owner, 2026-12-29)
FFD_NAMES = re.compile(r'^((fldchr|mc|mon|btlbg|feimg|sysimg|sys_etc_img|efcimg|btlchr)\d+(_\d+){1,2}\.png|mpkh?\d+(_\d+)?\.\w+|sndc?\d+_\d+\.\w+|.*\.(dat|msd|obb))$')


class Wrong(Exception):
    """A sentence about what is wrong with a module."""


def need(ok, text):
    if not ok: raise Wrong(text)


def kind_of(text):
    """('u8',) | ('text',) | ('ref', table) | ('list', element kind ...) of a column's type as written."""
    if text in NUMBERS or text == 'text': return (text,)
    if text.startswith('ref:'): return ('ref', text[4:])
    if text.startswith('list:'):
        inner = kind_of(text[5:])
        need(inner[0] in NUMBERS or inner[0] == 'ref', f'a list holds numbers or refs, not {text[5:]}')
        return ('list',) + inner
    raise Wrong(f'unknown type of column: {text}')


# ---------------------------------------------------------------------------------------------- the module as written
def providers():
    with open(PROVIDERS, encoding='utf-8') as f: return json.load(f)


def load(folder, music=True):
    """(manifest, {table name: table}) of a folder, checked. Raises Wrong. `music` False: the files of music/ are not there yet and are not asked for."""
    path = os.path.join(folder, 'module.json')
    need(os.path.isfile(path), 'there is no module.json')
    with open(path, encoding='utf-8') as f: m = json.load(f)
    need(m.get('format') == FORMAT, f'format must be {FORMAT}')
    need(isinstance(m.get('id'), str) and ID.match(m['id']) and len(m['id']) <= 57, 'id: small letters, digits and hyphens, 2 to 57')
    for key in ('title', 'version'): need(isinstance(m.get(key), str) and m[key].strip(), f'{key} is missing')
    for key in ('title', 'version', 'author'):                # they stand on one line of the card and in every save
        need(isinstance(m.get(key, ''), str) and len(m.get(key, '').encode('utf-8')) <= 200 and not any(c in m.get(key, '') for c in '\r\n\0'), f'{key}: one line of at most 200 bytes')
    need(isinstance(m.get('saves'), int) and m['saves'] >= 1, 'saves: a whole number from 1')
    need(isinstance(m.get('local'), bool), 'local: true (made from the owner\'s files, never given on) or false')
    sources = m.get('sources')
    need(isinstance(sources, list) and sources, 'sources: at least one game and edition')
    known = set()
    for s in sources:
        need(isinstance(s, dict) and all(isinstance(s.get(k), str) and s[k] for k in ('game', 'edition')), 'a source names game and edition')
        known.add((s['game'], s['edition']))
    book = providers()
    rules = m.get('ruleset')
    need(isinstance(rules, dict) and isinstance(rules.get('name'), str) and ID.match(rules['name']), 'ruleset.name is missing')
    need(rules['name'] != 'ffd', 'ruleset.name: ffd is the name of Final Fantasy Dimensions\' own rules')
    wanted = []                                             # tables the providers ask for
    chosen_all = []                                         # (slot, name, what the format says about it)
    for slot, about in book['slots'].items():
        chosen = rules.get(slot)
        need(chosen is not None or not about['required'], f'ruleset.{slot} is missing')
        if chosen is None: continue
        if about['kind'] == 'party':
            need(isinstance(chosen, dict) and all(isinstance(chosen.get(k), int) for k in ('active', 'reserve', 'parties')), 'ruleset.party: active, reserve, parties')
            need(1 <= chosen['active'] <= 8 and 0 <= chosen['reserve'] <= 64 and 1 <= chosen['parties'] <= 4, 'ruleset.party: 1 to 8 active, up to 64 in reserve, 1 to 4 parties')
            continue
        names = chosen if isinstance(chosen, list) else [chosen]
        need(about['many'] or not isinstance(chosen, list), f'ruleset.{slot} takes one provider')
        need(names and len(set(names)) == len(names), f'ruleset.{slot}: no provider, or one twice')
        for name in names:
            need(name in about['providers'], f'ruleset.{slot}: {name} is not a provider this format knows')
            spec = about['providers'][name]
            wanted += [t for t in spec.get('tables', []) if t not in spec.get('optional_tables', [])]
            chosen_all.append((slot, name, about['providers'][name]))
    doors(chosen_all)
    need(not set(rules) - set(book['slots']) - {'name'}, 'ruleset has a slot this format does not know: ' + ', '.join(sorted(set(rules) - set(book['slots']) - {'name'})))
    cheats = m.get('cheats', {})
    need(isinstance(cheats, dict) and set(cheats) <= set(book['cheats']) and all(isinstance(v, bool) for v in cheats.values()), 'cheats: ' + ', '.join(book['cheats']))
    listed = m.get('tables', {})
    need(isinstance(listed, dict), 'tables: a name and a file for each')
    tables = {}
    for name, file in listed.items():
        need(NAME.match(name), f'table {name}: small letters, digits and _')
        need(isinstance(file, str) and '..' not in file and not os.path.isabs(file), f'table {name}: its file must lie in the module')
        path = os.path.join(folder, file)
        need(os.path.isfile(path), f'table {name}: {file} is not there')
        with open(path, encoding='utf-8') as f: tables[name] = table(name, json.load(f), known)
    for name in wanted: need(name in tables, f'the ruleset needs the table {name}')
    for _slot, provider, about in chosen_all:               # and the columns its code reads, each of its kind
        for name, columns in about.get('columns', {}).items():
            if name not in tables and name in about.get('optional_tables', []):
                continue
            for column, kind in columns.items():
                need(tables[name]['kinds'].get(column) == kind_of(kind), f'{provider} reads {name}.{column} as {kind}: the table has ' + ('no such column' if column not in tables[name]['kinds'] else 'another kind'))
    if any(provider == 'prism-use' for _, provider, _ in chosen_all):
        for name in ('items', 'attacks'):
            for i, r in enumerate(tables[name]['rows']):
                need(r['field'] in ('', 'hp', 'mp', 'both', 'revive') and (not r['field'] or r['amount']),
                     f'{name} row {i}: invalid field remedy or missing amount')
    for name, t in tables.items():                          # refs lead to rows that are there
        for column, kind in t['kinds'].items():
            target = kind[-1] if kind[0] == 'ref' or kind[:2] == ('list', 'ref') else None
            if target is None: continue
            need(target in tables, f'{name}.{column} leads to the table {target}, which is not there')
            many = len(tables[target]['rows'])
            for n, row in enumerate(t['rows']):
                for v in (row[column] if kind[0] == 'list' else [row[column]]):
                    need(v is None or 0 <= v < many, f'{name} row {n}, {column}: there is no row {v} in {target}')
    files(folder, m, book)
    all_maps = maps(folder)
    start = m.get('start')
    if start is not None:
        need(isinstance(start, dict) and isinstance(start.get('party'), list), 'start.party: the characters a new game begins with')
        if 'characters' in tables:
            for v in start['party']: need(isinstance(v, int) and 0 <= v < len(tables['characters']['rows']), f'start.party: there is no character {v}')
        need(len(start['party']) <= rules['party']['active'] + rules['party']['reserve'], 'start.party has more characters than the party holds')
        if 'map' in start: need(start['map'] in all_maps, f'start.map: there is no map {start["map"]!r} in maps/')
    figures(folder, tables, start)
    story(folder, tables)
    look(folder, tables)
    menu_sounds(folder, tables)
    ways(tables, all_maps)
    vehicles(tables)
    songs(folder, tables, music)
    battle_pictures(folder, tables)
    dwellers(tables, all_maps)
    import module_fights; module_fights.check(tables, need)
    import module_scenes; module_scenes.check(tables, {n: all_maps[r['map']]['size'] for n, r in enumerate(tables['maps']['rows']) if r['map'] in all_maps} if 'maps' in tables and 'map' in tables['maps']['kinds'] else {}, need)
    parties(tables, rules['party'], start)
    return m, tables


def card(m):
    """The card FFSeraph reads, from a checked manifest: the game's card of the library with the lines of a module.

    The id on the card is 'module-' and the module's id: it names the save folder and the saves. Slots stand in the order of the
    format, the providers of a slot in the order of the manifest (the order of the menu's pages)."""
    book = providers(); r = m['ruleset']
    lines = ['FFSeraph game card 1', f'id=module-{m["id"]}', f'saves={m["saves"]}', f'title={m["title"]}', f'author={m.get("author", "")}',
             f'version={m["version"]}', 'base=ffd', f'ruleset={r["name"]}', f'content={FORMAT}', f'module={m["id"]}', f'local={int(m["local"])}']
    for slot, about in book['slots'].items():
        chosen = r.get(slot)
        if chosen is None: continue
        if about['kind'] == 'party': lines.append('party=%d %d %d' % (chosen['active'], chosen['reserve'], chosen['parties']))
        else: lines += [f'slot.{slot}={name}' for name in (chosen if isinstance(chosen, list) else [chosen])]
    lines += [f'cheat={name}' for name in book['cheats'] if m.get('cheats', {}).get(name)]
    if m.get('start') is not None: lines.append('start.party=' + ' '.join(str(v) for v in m['start']['party']))
    if (m.get('start') or {}).get('map'): lines.append('start.map=' + m['start']['map'])
    return '\n'.join(lines) + '\n'


def doors(chosen):
    """What a provider needs, another provider of the ruleset offers; and the ruleset holds one scale."""
    for slot, name, about in chosen:
        for door in about.get('needs', []):
            need(any(door in other.get('offers', []) for s, n, other in chosen if (s, n) != (slot, name)),
                 f'ruleset.{slot}: {name} needs "{door}", and no other provider of this ruleset offers it')
    scales = sorted({about.get('scale', 'any') for _, _, about in chosen} - {'any'})
    need(len(scales) <= 1, 'the ruleset mixes the scales of ' + ' and '.join(scales) + '; that needs the shared middle scale, which is not there yet')


def files(folder, m, book):
    """A module keeps its own folders and its own names: nothing lies under a name of Final Fantasy Dimensions' files."""
    if os.path.basename(os.path.dirname(os.path.abspath(folder))) == 'modules':
        need(os.path.basename(os.path.abspath(folder)) == m['id'], f'the folder modules/{os.path.basename(os.path.abspath(folder))} must be named as the id, {m["id"]}')
    for entry in sorted(os.listdir(folder)):
        path = os.path.join(folder, entry)
        if os.path.isdir(path):
            need(entry in book['folders'], f'{entry}/ is not a folder of a module (' + ', '.join(book['folders']) + ')')
            for name in sorted(os.listdir(path)):
                need(os.path.isfile(os.path.join(path, name)), f'{entry}/{name}: a folder of a module holds files only')
                need(FILE.match(name), f'{entry}/{name}: small letters, digits, _ and -, and one ending')
                need(not FFD_NAMES.match(name), f'{entry}/{name} has the form of a file of Final Fantasy Dimensions; a module names its files itself')
        else: need(entry in book['files'], f'{entry} does not belong at the top of a module (' + ', '.join(book['files']) + ')')


# ---------------------------------------------------------------------------------------------- a map
#: who stands on a square: nothing of the figure, its upper part, its lower part or both lie before the layers over the figures (not before those on top)
FRONT = '.123'
ROUND = ('', 'x', 'y', 'xy')                                # which way a map or a layer goes round, as two bits
LEVELS = 3                                                  # the most levels beside the first


def map_written(name, m, folder=None):
    """A map as written (maps/NAME.json), checked. With the module's folder, its sheets must be there (tilesets/SHEET.png)."""
    need(isinstance(m, dict) and m.get('map') == name, f'map {name}: its file names another map')
    size = m.get('size')
    need(isinstance(size, list) and len(size) == 2 and all(type(v) is int and 1 <= v <= 1024 for v in size), f'map {name}: size is [width, height], each 1 to 1024')
    w, h = size
    need(m.get('dots') in (16, 32), f'map {name}: dots (the side of a square) is 16 or 32')
    sheets = m.get('sheets')
    need(isinstance(sheets, list) and 1 <= len(sheets) <= 255 and len(set(sheets)) == len(sheets) and all(isinstance(v, str) and FILE.match(v + '.png') for v in sheets),
         f'map {name}: sheets are 1 to 255 names of tilesets/NAME.png, each once')
    if folder is not None:
        for sheet in sheets: need(os.path.isfile(os.path.join(folder, 'tilesets', sheet + '.png')), f'map {name}: tilesets/{sheet}.png is not there')
    layers = m.get('layers')
    need(isinstance(layers, list) and 1 <= len(layers) <= 8, f'map {name}: 1 to 8 layers')
    under = [bool(isinstance(l, dict) and l.get('under')) for l in layers]; top = [bool(isinstance(l, dict) and l.get('top')) for l in layers]
    need(under[0] and under == sorted(under, reverse=True), f'map {name}: the layers under the figures come first, and there is at least one')
    need(top == sorted(top) and not any(a and b for a, b in zip(under, top)), f'map {name}: the layers on top of everything come last, and none of them is under the figures')
    light = [bool(isinstance(l, dict) and l.get('light')) for l in layers]
    need(not any(light) or light == top, f'map {name}: light are all layers on top or none')
    for n, l in enumerate(layers):
        need(isinstance(l, dict) and type(l.get('under')) is bool, f'map {name} layer {n}: under is true or false')
        need('top' not in l or l['top'] is True, f'map {name} layer {n}: top is true or not there')
        need('light' not in l or l['light'] is True, f'map {name} layer {n}: light is true or not there')
        need(not set(l) - {'under', 'top', 'light', 'tiles', 'round', 'pace'}, f'map {name} layer {n}: an entry this format does not know: ' + ', '.join(sorted(set(l) - {'under', 'top', 'light', 'tiles', 'round', 'pace'})))
        need('round' not in l or l['round'] in ROUND[1:], f'map {name} layer {n}: round is x, y or xy')
        need('pace' not in l or isinstance(l['pace'], list) and len(l['pace']) == 2 and all(type(v) is int and 0 <= v < 256 for v in l['pace']) and l['pace'] != [16, 16], f'map {name} layer {n}: pace is [across, down], each 0 to 255 sixteenths of the map\'s, not both 16')
        rows = l.get('tiles')
        need(isinstance(rows, list) and len(rows) == h and all(isinstance(r, list) and len(r) == w for r in rows), f'map {name} layer {n}: tiles are {h} rows of {w}')
        for y, row in enumerate(rows):
            for x, v in enumerate(row):
                need(type(v) is int and 0 <= v < 65536 and (v >> 8) < len(sheets), f'map {name} layer {n}, square {x},{y}: {v!r} is not a tile of its sheets (sheet * 256 + tile, 0 for nothing)')
    need('round' not in m or m['round'] in ROUND[1:], f'map {name}: round is x, y or xy')
    need('view' not in m or m['view'] == 'free', f'map {name}: view is "free" or not there')
    need('beyond' not in m or type(m['beyond']) is int and 0 < m['beyond'] < 65536 and m['beyond'] >> 8 < len(sheets), f'map {name}: beyond is a tile of its sheets')
    walls = m.get('walls'); lined = lambda rows, signs: isinstance(rows, list) and len(rows) == h and all(isinstance(r, str) and len(r) == w and set(r) <= set(signs) for r in rows)
    need(lined(walls, WALLS), f'map {name}: walls are {h} lines of {w} signs: "." free, "#" blocked, "+" open whatever the sides say, 0 to e the sides that are open (1 up, 2 down, 4 left, 8 right)')
    levels = m.get('levels', [])
    need('levels' not in m or isinstance(levels, list) and 1 <= len(levels) <= LEVELS and all(isinstance(l, dict) for l in levels), f'map {name}: levels are 1 to {LEVELS} more levels, each with walls')
    need('levels' in m or 'lifts' not in m, f'map {name}: lifts lead to a level, and the map has only one')
    for n, l in enumerate((m, *levels)):
        need(n == 0 or lined(l.get('walls'), WALLS) and not set(l) - {'walls', 'front', 'lifts', 'round'}, f'map {name}, level {n}: it has walls as the map has, and may have front, lifts and round, nothing else')
        need(n == 0 or 'round' not in l or l['round'] in ROUND and l['round'] != m.get('round', ''), f'map {name}, level {n}: round is x, y, xy or empty, where one does not walk round on it as on the first level')
        need(n == 0 or 'front' not in l or lined(l['front'], FRONT) and any(set(r) != {'.'} for r in l['front']), f'map {name}, level {n}: front is {h} lines of {w} signs as the map\'s, not all of them "."')
        need('lifts' not in l or lined(l['lifts'], '.' + ''.join(str(k) for k in range(len(levels) + 1) if k != n)) and any(set(r) != {'.'} for r in l['lifts']), f'map {name}, level {n}: lifts are {h} lines of {w} signs, not all of them ".": "." nothing, else the number of another level (0 the first)')
    if 'front' in m:
        front = m['front']
        need(isinstance(front, list) and len(front) == h and all(isinstance(r, str) and len(r) == w and set(r) <= set(FRONT) for r in front) and any(set(r) != {'.'} for r in front),
             f'map {name}: front is {h} lines of {w} signs, not all of them ".": "." the figure lies under the layers over it, 1 its upper part lies before them, 2 its lower part, 3 both')
    if 'behind' in m:
        far = m['behind']; whole = lambda k, low, high: type(far.get(k, low)) is int and low <= far.get(k, low) <= high
        pair = lambda k, low, high, no: k not in far or isinstance(far[k], list) and len(far[k]) == 2 and all(type(v) is int and low <= v <= high for v in far[k]) and far[k] != no
        need(isinstance(far, dict) and far and not set(far) - {'colour', 'picture', 'pictures', 'ticks', 'pace', 'drift'}, f'map {name}: behind has colour, picture, pictures, ticks, pace and drift, nothing else')
        need('colour' not in far or isinstance(far['colour'], list) and len(far['colour']) == 3 and all(type(v) is int and 0 <= v < 256 for v in far['colour']) and any(far['colour']), f'map {name}: the colour behind is [red, green, blue], each 0 to 255; black is what it is without one')
        need('picture' in far or set(far) == {'colour'}, f'map {name}: behind has pictures, ticks, pace and drift only with a picture')
        if 'picture' in far:
            need(isinstance(far['picture'], str) and FILE.match(far['picture'] + '.png'), f'map {name}: the picture behind is a name of backdrops/NAME.png')
            need(('pictures' in far) == ('ticks' in far) and ('pictures' not in far or whole('pictures', 2, 255) and whole('ticks', 1, 65535)), f'map {name}: pictures (2 to 255) behind one another come with ticks (the steps of the game each is seen)')
            need(pair('pace', 0, 255, [16, 16]) and pair('drift', -128, 127, [0, 0]), f'map {name}: pace behind is [across, down] in sixteenths of the map\'s, drift is [across, down] in dots a step of the game; neither is there where it says nothing')
            if folder is not None:
                path = os.path.join(folder, 'backdrops', far['picture'] + '.png'); need(os.path.isfile(path), f'map {name}: backdrops/{far["picture"]}.png is not there')
                with open(path, 'rb') as f: across, down = struct.unpack('>2I', f.read(24)[16:24])
                many = far.get('pictures', 1); need(across >= 16 and down % many == 0 and down // many >= 16, f'map {name}: backdrops/{far["picture"]}.png is {across} x {down} dots; it should hold {many} pictures one below the other, each at least 16 x 16')
    if 'moving' in m:
        moving = m['moving']; need(isinstance(moving, list) and 1 <= len(moving) < 65536, f'map {name}: moving is a list of tiles')
        for v in moving:
            need(isinstance(v, list) and len(v) == 4 and all(type(k) is int for k in v), f'map {name}: a tile that moves is [tile, pictures, ticks, how]')
            need(0 < v[0] < 65536 and v[0] >> 8 < len(sheets) and v[1] >= 2 and (v[0] & 255) + v[1] <= 256 and 1 <= v[2] < 65536 and v[3] in (0, 1), f'map {name}: {v} is no tile that moves: a tile of its sheets, how many pictures (it and the tiles after it, at least 2), the steps of the game each is seen, 0 they come round or 1 they go back and forth')
        need([v[0] for v in moving] == sorted({v[0] for v in moving}), f'map {name}: the tiles that move stand in their order, each once')
    start = m.get('start')
    need(isinstance(start, dict) and type(start.get('x')) is int and type(start.get('y')) is int and start.get('facing') in FACINGS, f'map {name}: start has x, y and facing (' + ', '.join(FACINGS) + ')')
    need(0 <= start['x'] < w and 0 <= start['y'] < h and walls[start['y']][start['x']] != '#', f'map {name}: the start must lie on a free square of the map')
    known = {'map', 'size', 'dots', 'sheets', 'layers', 'walls', 'front', 'start', 'round', 'view', 'beyond', 'lifts', 'levels', 'behind', 'moving'}
    need(not set(m) - known, f'map {name}: an entry this format does not know: ' + ', '.join(sorted(set(m) - known)))
    return m


def edges(m): return any(k in m for k in ('round', 'view', 'beyond')) or any('round' in l or 'pace' in l for l in m['layers'])


def map_pack(m):
    """A checked map as packed (maps/NAME.map): one part after the other, each filled up to a multiple of 4 with zeros."""
    pad = lambda b: bytes(b) + b'\0' * (-len(b) % 4)
    w, h = m['size']; under = sum(1 for l in m['layers'] if l['under'])
    top = sum(1 for l in m['layers'] if l.get('top')); front = m.get('front')
    body = struct.pack('<HHHBBBBHHBB', w, h, m['dots'], len(m['layers']), under, len(m['sheets']), FACINGS.index(m['start']['facing']), m['start']['x'], m['start']['y'], top, (1 if front else 0) | (2 if any(l.get('light') for l in m['layers']) else 0) | (4 if edges(m) else 0) | (8 if m.get('levels') else 0) | (16 if m.get('behind') else 0) | (32 if m.get('moving') else 0))
    body += pad(b''.join(s.encode('ascii') + b'\0' for s in m['sheets']))
    for l in m['layers']: body += pad(struct.pack(f'<{w * h}H', *[v for row in l['tiles'] for v in row]))
    body += pad(bytes(WALLS[c] for row in m['walls'] for c in row))
    if front: body += pad(bytes(FRONT.index(c) for row in front for c in row))
    if edges(m):
        body += struct.pack('<HBB', m.get('beyond', 0), ROUND.index(m.get('round', '')) | (4 if m.get('view') else 0), 0)
        for l in m['layers']: body += struct.pack('<BBBB', ROUND.index(l.get('round', '')), *l.get('pace', (16, 16)), 0)
    if m.get('levels'):
        lifts = lambda l: pad(bytes(0 if c == '.' else int(c) + 1 for row in l['lifts'] for c in row)) if 'lifts' in l else pad(bytes(w * h))
        body += bytes([len(m['levels'])] + [1 + ROUND.index(l['round']) if 'round' in l else 0 for l in m['levels']]).ljust(4, b'\0') + lifts(m)
        for l in m['levels']: body += pad(bytes(WALLS[c] for row in l['walls'] for c in row)) + pad(bytes(FRONT.index(c) for row in l['front'] for c in row) if 'front' in l else bytes(w * h)) + lifts(l)
    if m.get('behind'):
        far = m['behind']; body += struct.pack('<4BH2b2BH', *far.get('colour', (0, 0, 0)), far.get('pictures', 1) if 'picture' in far else 0, far.get('ticks', 0), *far.get('drift', (0, 0)), *far.get('pace', (16, 16)), 0)
        if 'picture' in far: body += pad(far['picture'].encode('ascii') + b'\0')
    if m.get('moving'): body += struct.pack('<HH', len(m['moving']), 0) + b''.join(struct.pack('<HBBHH', tile, many, how, ticks, 0) for tile, many, ticks, how in m['moving'])
    return MAP_MAGIC + struct.pack('<HHI', MAP_VERSION, 0, 12 + len(body)) + body


def map_read(b):
    """A packed map as written (without its name). Every byte is read, and what fills a part up must be zero."""
    need(len(b) >= 28 and b[:4] == MAP_MAGIC, 'this is not a packed map of a module')
    version, zero, size = struct.unpack_from('<HHI', b, 4)
    need(version == MAP_VERSION and zero == 0, f'version {version} is not read here')
    need(size == len(b) and size % 4 == 0, 'the size in the header does not fit the file')
    w, h, dots, layers, under, sheets, facing, x, y, top, flags = struct.unpack_from('<HHHBBBBHHBB', b, 12)
    need(1 <= w <= 1024 and 1 <= h <= 1024 and dots in (16, 32) and 1 <= layers <= 8 and 1 <= under <= layers and sheets >= 1 and facing < 4 and top <= layers - under and flags < 64 and (top or not flags & 2), 'the head of the map is not one this format knows')
    at = 28; names = []
    for _ in range(sheets):
        end = b.find(b'\0', at); need(end > at, 'the name of a sheet is cut off or empty')
        try: name = b[at:end].decode('ascii')
        except UnicodeDecodeError: raise Wrong('the name of a sheet is not plain letters') from None
        need(FILE.match(name + '.png') and name not in names, 'the name of a sheet is not a name of a module, or is there twice'); names.append(name); at = end + 1

    def filled(at):
        end = at + (-at % 4); need(end <= len(b) and not any(b[at:end]), 'what fills a part up is not zero'); return end
    at = filled(at); cells = w * h; out_layers = []
    for n in range(layers):
        need(at + 2 * cells <= len(b), 'a layer is cut off')
        words = struct.unpack_from(f'<{cells}H', b, at); at = filled(at + 2 * cells)
        need(all((v >> 8) < sheets for v in words), 'a tile names a sheet the map has not')
        out_layers.append({'under': n < under, **({'top': True, **({'light': True} if flags & 2 else {})} if n >= layers - top else {}), 'tiles': [list(words[r * w:(r + 1) * w]) for r in range(h)]})
    need(at + cells <= len(b), 'the walls are cut off')
    marks = b[at:at + cells]; at = filled(at + cells)
    need(all(v in SIGNS for v in marks), 'a square has a mark this format does not know')
    lies = None
    if flags & 1:
        need(at + cells <= len(b), 'the marks of who lies in front are cut off')
        lies = b[at:at + cells]; at = filled(at + cells)
        need(all(v < len(FRONT) for v in lies) and any(lies), 'a square has a mark this format does not know, or none has one')
    more = {}
    if flags & 4:
        need(at + 4 + 4 * layers <= len(b), 'what is said of the edges is cut off')
        beyond, bits, zero = struct.unpack_from('<HBB', b, at); at += 4
        need(bits < 8 and not zero and beyond >> 8 < sheets, 'what is said of the edges is not what this format knows')
        more = {**({'round': ROUND[bits & 3]} if bits & 3 else {}), **({'view': 'free'} if bits & 4 else {}), **({'beyond': beyond} if beyond else {})}; said = bool(more)
        for l in out_layers:
            bits, across, down, zero = b[at:at + 4]; at += 4
            need(bits < 4 and not zero, 'what is said of the edges is not what this format knows')
            if bits: l['round'] = ROUND[bits]
            if (across, down) != (16, 16): l['pace'] = [across, down]
            said = said or 'round' in l or 'pace' in l
        need(said, 'the part about the edges says nothing')
    lines = lambda marks, signs: [''.join(signs[v] for v in marks[r * w:(r + 1) * w]) for r in range(h)]
    if flags & 8:
        need(at + 4 <= len(b) and 1 <= b[at] <= LEVELS, 'the number of levels is not one this format knows')
        many = b[at]; around = b[at + 1:at + 4]; at += 4; levels = []
        need(all(v <= 4 and (not v or n < many and ROUND[v - 1] != more.get('round', '')) for n, v in enumerate(around)), 'how one walks round on a level is not what this format knows')

        def plane(at, right, what):
            need(at + cells <= len(b), what + ' of a level are cut off'); marks = b[at:at + cells]; need(all(right(v) for v in marks), 'a square of a level has a mark this format does not know'); return marks, filled(at + cells)
        for n in range(many + 1):
            level = {}
            if n: marks_, at = plane(at, lambda v: v in SIGNS, 'the walls'); level['walls'] = lines(marks_, SIGNS); marks_, at = plane(at, lambda v: v < len(FRONT), 'the marks of who lies in front'); level.update({'front': lines(marks_, FRONT)} if any(marks_) else {})
            marks_, at = plane(at, lambda v: v <= many + 1 and v != n + 1, 'the lifts'); level.update({'lifts': lines(marks_, '.' + ''.join(map(str, range(many + 1))))} if any(marks_) else {})
            if n and around[n - 1]: level['round'] = ROUND[around[n - 1] - 1]
            levels.append(level)
        more.update(levels[0]); more['levels'] = levels[1:]
    if flags & 16:
        need(at + 12 <= len(b), 'what lies behind is cut off')
        red, green, blue, many, ticks, right, down, across, along, zero = struct.unpack_from('<4BH2b2BH', b, at); at += 12; far = {**({'colour': [red, green, blue]} if red or green or blue else {})}
        need(not zero, 'what lies behind is not what this format knows')
        if many:
            end = b.find(b'\0', at); need(end >= at, 'the name of what lies behind is cut off')
            try: far['picture'] = b[at:end].decode('ascii')
            except UnicodeDecodeError: raise Wrong('the name of what lies behind is not plain letters') from None
            need(FILE.match(far['picture'] + '.png') and (ticks > 0) == (many > 1), 'what lies behind is not what this format knows'); at = filled(end + 1)
            far.update({**({'pictures': many, 'ticks': ticks} if many > 1 else {}), **({'pace': [across, along]} if (across, along) != (16, 16) else {}), **({'drift': [right, down]} if right or down else {})})
        else: need(far and (ticks, right, down, across, along) == (0, 0, 0, 16, 16), 'what lies behind is not what this format knows')
        more['behind'] = far
    if flags & 32:
        need(at + 4 <= len(b), 'the tiles that move are cut off'); many, zero = struct.unpack_from('<HH', b, at); at += 4
        need(many and not zero and at + 8 * many <= len(b), 'the tiles that move are cut off, or there are none'); more['moving'] = moving = []
        for _ in range(many):
            tile, pictures, how, ticks, zero = struct.unpack_from('<HBBHH', b, at); at += 8
            need(tile and tile >> 8 < sheets and pictures >= 2 and (tile & 255) + pictures <= 256 and how < 2 and ticks and not zero and (not moving or moving[-1][0] < tile), 'a tile that moves is not one this format knows')
            moving.append([tile, pictures, ticks, how])
    need(at == len(b), 'bytes after the last part')
    need(x < w and y < h and marks[y * w + x] != 1, 'the start does not lie on a free square of the map')
    return {'size': [w, h], 'dots': dots, 'sheets': names, 'layers': out_layers, 'walls': [''.join(SIGNS[v] for v in marks[r * w:(r + 1) * w]) for r in range(h)],
            **({'front': lines(lies, FRONT)} if lies else {}), **more, 'start': {'x': x, 'y': y, 'facing': FACINGS[facing]}}


def maps(folder):
    """{name: map} of the maps a module has as written, each checked against the module's sheets."""
    out = {}; where = os.path.join(folder, 'maps')
    for file in sorted(os.listdir(where)) if os.path.isdir(where) else []:
        if not file.endswith('.json'): continue
        with open(os.path.join(where, file), encoding='utf-8') as f: out[file[:-5]] = map_written(file[:-5], json.load(f), folder)
    for file in sorted(os.listdir(where)) if os.path.isdir(where) else []:    # a packed map says what its written twin says
        if not file.endswith('.map'): continue
        with open(os.path.join(where, file), 'rb') as f: packed = map_read(f.read())
        need(file[:-4] in out, f'maps/{file} has no written twin maps/{file[:-4]}.json')
        need(packed == {k: v for k, v in out[file[:-4]].items() if k != 'map'}, f'maps/{file} does not say what maps/{file[:-4]}.json says: pack it again')
    return out


# ---------------------------------------------------------------------------------------------- the ways between maps
def ways(tables, lands):
    """The table `exits`, when it has the column `way` (format.md, "Ways between maps"; the rule: tools/module_ways.py). Without that column nobody walks through it."""
    import module_ways
    t = tables.get('exits')
    if t is None or 'way' not in t['kinds']: return
    need('maps' in tables and tables['maps']['kinds'].get('map') == ('text',), 'the ways of the table exits need the table maps with a column map, the names of the files')
    for c in module_ways.NEEDED: need(c in t['kinds'], f'exits has no column {c}')
    for c in (*module_ways.NEEDED, *module_ways.ALLOWED): need(t['kinds'].get(c, ('u8',))[0] in (*NUMBERS, 'ref'), f'exits.{c} is a number')
    many = len(tables['maps']['rows']); within = {'way': (0, 2), 'facing_to': (0, 4), 'wide': (1, 1024), 'high': (1, 1024), 'there': (0, 1), 'asked': (0, 1), 'remembers': (0, 1), 'map': (0, many - 1), 'to_map': (-1, many - 1), 'level': (-1, LEVELS), 'to_level': (0, LEVELS)}; land = lambda n: lands.get(tables['maps']['rows'][n]['map']) if n >= 0 else None
    for n, row in enumerate(t['rows']):
        for c, (least, most) in within.items(): need(c not in row or row[c] is not None and least <= row[c] <= most, f'exits row {n}: {c} is {least} to {most}, not {row.get(c)}')
        for c in ('x', 'y', 'to_x', 'to_y'): need(abs(row[c]) <= 4096, f'exits row {n}: {c} lies on no map')
        for c, m in (('level', land(row['map'])), ('to_level', land(row['to_map']))): need(not m or row.get(c, 0) <= len(m.get('levels', ())), f'exits row {n}: {c} {row.get(c)} is a level its map does not have')


def vehicles(tables):
    """The tables `vehicles` and `vehicle_squares` (format.md, "Vehicles"; the rule: tools/module_vehicles.py), and the column `by` of the ways."""
    import module_vehicles as V
    t, r = tables.get('vehicles'), tables.get('vehicle_squares'); many = len(t['rows']) if t else 0; bits = (1 << many) - 1
    ways_ = tables.get('exits')
    if ways_ and 'by' in ways_['kinds'] and 'way' in ways_['kinds']:
        for n, row in enumerate(ways_['rows']):
            need(0 <= row['by'] <= bits, f'exits row {n}: by names a vehicle the table vehicles does not have'); need(row.get('rides', 0) in (0, 1), f'exits row {n}: rides is 0 or 1'); need(row['by'] or not row.get('rides', 0), f'exits row {n}: rides 1 without a vehicle in by')
    if t is None or 'gets_in' not in t['kinds']: need(r is None or 'by' not in r['kinds'], 'the table vehicle_squares needs the table vehicles'); return
    need(r is not None, 'the table vehicles needs the table vehicle_squares: what each tile lets pass'); need(many <= 16, f'vehicles has {many} rows; there can be 16')
    k = t['kinds']
    for c in V.NEEDED: need(c in k, f'vehicles has no column {c}')
    need(k['name'] == ('text',), 'vehicles.name is text'); need(k['figure'] == ('ref', 'figures'), 'vehicles.figure is ref:figures'); need(k.get('becomes', ('ref', 'vehicles')) == ('ref', 'vehicles'), 'vehicles.becomes is ref:vehicles'); need(k.get('rests', ('ref', 'figures')) == ('ref', 'figures'), 'vehicles.rests is ref:figures')
    within = {'gets_in': (0, 2), 'gets_out': (0, 1), 'waits': (0, 1), 'enters': (0, 1), 'quick': (1, 8), 'battles': (0, 1), 'there': (0, 1), 'looks': (0, 3), 'song': (-1, 65535)}; maps_ = len(tables['maps']['rows']) if 'maps' in tables else 0
    for c in within: need(k.get(c, ('u8',))[0] in NUMBERS, f'vehicles.{c} is a number')
    for n, row in enumerate(t['rows']):
        need(row['name'] and row['figure'] is not None, f'vehicles row {n} has no name or no figure')
        for c, (least, most) in within.items(): need(c not in row or least <= row[c] <= most, f'vehicles row {n}: {c} is {least} to {most}, not {row.get(c)}')
        need(row.get('becomes') != n, f'vehicles row {n} becomes itself')
        need(not row.get('there', 0) or row['gets_in'] == 1 or all(c in row for c in ('map', 'x', 'y')) and 0 <= row['map'] < maps_, f'vehicles row {n}: there 1 without a place where it waits')
    k = r['kinds']; seen = set()
    for c in (*V.SQUARES, *(c for c in V.DIVES if c in k)): need(k.get(c, ('',))[0] in (*NUMBERS, 'ref'), f'vehicle_squares.{c} is a number')
    for n, row in enumerate(r['rows']):
        for c in ('by', 'out', 'dives'): need(0 <= row.get(c, 0) <= bits, f'vehicle_squares row {n}: {c} names a vehicle the table vehicles does not have')
        need(row['map'] is not None and 0 <= row['map'] < maps_, f'vehicle_squares row {n}: there is no such map'); need((row['map'], row['tile']) not in seen, f'vehicle_squares row {n}: this tile of the map is told twice'); seen.add((row['map'], row['tile']))
        need(not row.get('dives', 0) or row.get('dives_to') is not None and 0 <= row['dives_to'] < maps_, f'vehicle_squares row {n}: dives without a map to come to')


def songs(folder, tables, music=True):
    """The table `songs` against the files in music/ (format.md, "Songs on the maps"; the rule: tools/module_songs.py). A file that is not .ogg or .wav (a MIDI) is kept, but nobody hears it."""
    import module_songs as S
    t = tables.get('songs')
    if t is None or 'file' not in t['kinds']: return
    need(t['kinds']['file'] == ('text',), 'songs.file is text')
    for c in ('number', 'loop_first', 'loop_last', 'repeats', 'old_first', 'old_last'): need(c not in t['kinds'] or t['kinds'][c][0] in NUMBERS, f'songs.{c} is a number')
    for of, c in (('maps', 'song'), ('maps', 'battle_song'), ('maps', 'won_song'), ('maps', 'lost_song'), ('battles', 'song')):
        if of in tables and c in tables[of]['kinds']: need(tables[of]['kinds'][c][0] in NUMBERS, f'{of}.{c} is a number: that of a song, or -1 for one that says nothing')
    told = [n for n in (r.get('number', i) for i, r in enumerate(t['rows'])) if n >= 0]; need(len(set(told)) == len(told), 'songs: two rows have one number')
    for n, r in enumerate(t['rows']):
        need(r.get('repeats', 1) in (0, 1), f'songs row {n}: repeats is 0 or 1')
        for column, a, z in (('file', 'loop_first', 'loop_last'), ('file_old', 'old_first', 'old_last')):
            file = r.get(column) or ''
            if not music or not file.endswith(S.PLAYED): continue
            path = os.path.join(folder, 'music', file); need(os.path.isfile(path), f'songs row {n}: music/{file} is not there')
            try: frames = S.head(path)[2]
            except (ValueError, struct.error, IndexError) as e: raise Wrong(f'music/{file} {e}')
            need(frames > 0, f'music/{file} is empty'); first, last = r.get(a, -1), r.get(z, -1)
            need((first, last) in ((-1, -1), (0, 0)) or 0 <= first < last, f'songs row {n}: {a} {first} and {z} {last} are no loop')
            for c, v in ((a, first), (z, last)): need(v < frames, f'songs row {n}: {c} {v} lies behind the end of music/{file} ({frames} samples)')


# ---------------------------------------------------------------------------------------------- several parties
def parties(tables, sizes, start):
    """The table `parties`, when it has the column `members` (format.md, "Several parties"): who stands where in each party of a new game."""
    t = tables.get('parties')
    if t is None or 'members' not in t['kinds']: return
    k, many = t['kinds'], len(tables['characters']['rows']) if 'characters' in tables else 0
    need(k.get('name') == ('text',) and k['members'][0] == 'list' and k['members'][1] in ('i8', 'i16', 'i32'), 'parties: name is text, members a list of numbers that may be -1')
    need(k.get('back', ('list', 'u8')) == ('list', 'u8'), 'parties.back is list:u8')
    need(len(t['rows']) == sizes['parties'], f'parties has {len(t["rows"])} rows, and ruleset.party says {sizes["parties"]} parties')
    for n, row in enumerate(t['rows']):
        there = [v for v in row['members'] if v != -1]
        need(all(0 <= v < many for v in there) and len(set(there)) == len(there), f'parties row {n}: members are characters, nobody twice, -1 for an empty place')
        need(len(row['members']) <= sizes['active'] + sizes['reserve'], f'parties row {n}: more members than a party has places')
        need('back' not in row or len(row['back']) == len(row['members']) and set(row['back']) <= {0, 1}, f'parties row {n}: back says 0 or 1 for each of the members')
    if start is not None and t['rows']:
        first = list(t['rows'][0]['members'])
        while first and first[-1] == -1: first.pop()
        need(start['party'] == first, 'start.party is not who stands in the first row of parties')


# ---------------------------------------------------------------------------------------------- people and chests
def dwellers(tables, lands):
    """The tables `people`, when it has the column `says`, and `chests`, when it has `mark` (format.md, "People and chests"; the rule: tools/module_people.py). `lands`: {name of a map: the map}."""
    import module_people as P
    numbers = lambda t, name, columns: [need(t['kinds'].get(c, ('u8',))[0] in (*NUMBERS, 'ref'), f'{name}.{c} is a number') for c in columns]
    for name, marked, needed, allowed, within in (
            ('people', 'says', P.PEOPLE, P.PEOPLE_ALLOWED, {'facing': (0, 3), 'solid': (0, 1), 'turns': (0, 1), 'moves': (0, 1), 'treads': (0, 1), 'pause': (1, 65535), 'pace': (1, 255), 'over': (0, P.FAR), 'heals': (0, 7), 'level': (-1, LEVELS), 'there': (0, 1)}),
            ('chests', 'mark', P.CHESTS, P.CHESTS_ALLOWED, {'mark': (0, 65535), 'number': (-1, 1 << 30), 'count': (1, 65535), 'gil': (0, (1 << 32) - 1), 'stone': (-1, 65535), 'solid': (0, 1), 'level': (0, LEVELS), 'there': (0, 1)})):
        t = tables.get(name)
        if t is None or marked not in t['kinds']: continue
        need('maps' in tables and tables['maps']['kinds'].get('map') == ('text',), f'the table {name} needs the table maps with a column map, the names of the files')
        for c in needed: need(c in t['kinds'], f'{name} has no column {c}')
        numbers(t, name, [c for c in (*needed, *allowed) if c not in ('says', 'keeps')])
        if name == 'people':
            if 'opens_shop' in t['kinds']:
                numbers(t, name, ['opens_shop'])
                within['opens_shop'] = (-1, len(tables.get('shops', {}).get('rows', [])) - 1)
            need(t['kinds']['says'] == ('list', 'ref', 'talk') and t['kinds']['figure'] == ('ref', 'figures'), 'people.says is list:ref:talk, and people.figure ref:figures')
            need('keeps' not in t['kinds'] or t['kinds']['keeps'][0] == 'list' and t['kinds']['keeps'][1] in NUMBERS, 'people.keeps is a list of numbers')
            need(all(tables['talk']['kinds'].get(c) == ('text',) for c in P.TALK_COLUMNS), 'the table talk has two columns of text, speaker and text')
        else: need('bag' in tables or all(r.get('number', -1) < 0 for r in t['rows']), 'a chest holds something of the bag, and there is no table bag')
        many = len(tables['maps']['rows'])
        for n, row in enumerate(t['rows']):
            for c, (least, most) in within.items(): need(c not in row or row[c] is not None and least <= row[c] <= most, f'{name} row {n}: {c} is {least} to {most}, not {row.get(c)}')
            need(row['map'] is not None and 0 <= row['map'] < many, f'{name} row {n}: map is no row of maps')
            for c in ('x', 'y'): need(abs(row[c]) <= 4096, f'{name} row {n}: {c} lies on no map')
            land = lands.get(tables['maps']['rows'][row['map']]['map'])
            need(not land or all(0 <= k < land['size'][0] * land['size'][1] for k in row.get('keeps', ())), f'{name} row {n}: keeps names a square its map does not have')
            need(not land or row.get('level', 0) <= len(land.get('levels', ())), f'{name} row {n}: level {row.get("level")} is a level its map does not have')
            need(row.get('level', 0) >= 0 or not row.get('solid', 1) and not row.get('moves', 0) and not row['says'], f'{name} row {n}: who is on no level (-1) is only seen: not solid, does not walk about and says nothing')
            if name != 'chests': continue
            for c in ('closed', 'opened') if land else (): need(not row.get(c) or row[c] >> 8 < len(land['sheets']), f'{name} row {n}: {c} is on a sheet its map does not have')


# ---------------------------------------------------------------------------------------------- figures
#: the table `figures`: a walking figure of the field, its sheet in figures/NAME.png (format.md)
FIGURE_COLUMNS = {'name': ('text',), 'walk': ('list', 'u8'), 'ticks': ('u8',)}
#: a sheet of a character is laid out as Dimensions' own (tools/module_pictures.py): its size, and the three columns of the walk
FIGURE_SHEET, FIGURE_WALK = (256, 512), 5          # or twice as large both ways, for who does not fit a cell of 48 x 48 (512 x 1024, cells of 96 x 96)


def png_size(path):
    """(width, height) of a PNG from its head."""
    with open(path, 'rb') as f: head = f.read(24)
    need(len(head) == 24 and head[:8] == b'\x89PNG\r\n\x1a\n' and head[12:16] == b'IHDR', f'{os.path.basename(path)} is not a PNG')
    return struct.unpack('>II', head[16:24])


#: the table `look`: a game's own look of the menus, its pictures in icons/NAME.png (format.md)
LOOK_COLUMNS = {'name': ('text',), 'frame': ('text',), 'corner': ('u8',), 'inset': ('u8',), 'corners': ('list', 'u8'), 'hand': ('text',), 'ink': ('list', 'u8'),
                'ink_heading': ('list', 'u8'), 'ink_dim': ('list', 'u8'), 'ink_shadow': ('list', 'u8')}


def battle_pictures(folder, tables):
    """The tables `monster_pictures` and `backdrops` against the files they name (format.md, "The pictures of a battle")."""
    for name, by, least in (('monster_pictures', 'monster', (4, 4)), ('backdrops', 'ground', (160, 120))):
        t = tables.get(name)
        if t is None: continue
        need(set(t['kinds']) == {by, 'picture'} and t['kinds']['picture'] == ('text',) and t['kinds'][by][0] in (*NUMBERS, 'ref'), f'{name} has the columns {by}, a number, and picture, a text')
        if by == 'monster': need(t['kinds'][by] == ('ref', 'monsters'), 'monster_pictures.monster is ref:monsters')
        told = [r[by] for r in t['rows']]; need(None not in told and len(set(told)) == len(told), f'{name}: two rows are about one {by}, or one about none')
        for n, r in enumerate(t['rows']):
            path = os.path.join(folder, 'monsters' if by == 'monster' else 'backdrops', r['picture'] + '.png')
            need(FILE.fullmatch(r['picture'] + '.png') and os.path.isfile(path), f'{name} row {n}: {os.path.relpath(path, folder)} is not there')
            size = png_size(path); need(all(a <= b <= 2048 for a, b in zip(least, size)), f'{os.path.relpath(path, folder)} is {size[0]} x {size[1]} dots: {least[0]} x {least[1]} to 2048 x 2048')


def look(folder, tables):
    """The table `look` against the pictures in icons/: a row a look, the first is the one a game begins with."""
    t = tables.get('look')
    if t is None: return
    for column, kind in LOOK_COLUMNS.items(): need(t['kinds'].get(column) == kind, f'table look: column {column} must be {":".join(kind)}')
    patterned = 'fill' in t['kinds']
    need(not patterned or t['kinds']['fill'] == ('text',), 'table look: column fill must be text')
    need(1 <= len(t['rows']) <= 8, 'table look: a module has one look, or up to eight to choose from')
    names = [r['name'] for r in t['rows']]
    need(len(set(names)) == len(names) and all(names) or len(names) == 1, 'table look: every look has a name of its own')
    for row in t['rows']:
        for column in ('frame', 'hand', 'fill')[:2 + patterned]:
            name = row[column]
            if column == 'fill' and not name: continue
            need(FILE.match(name + '.png') and not FFD_NAMES.match(name + '.png'), f'table look: {name!r} is not a name of a module')
            need(os.path.isfile(os.path.join(folder, 'icons', name + '.png')), f'table look: icons/{name}.png is not there')
        side = 2 * row['corner'] + 1
        need(row['corner'] >= 1 and png_size(os.path.join(folder, 'icons', row['frame'] + '.png')) == (side, side),
             f'icons/{row["frame"]}.png must be {side} x {side}: a corner of {row["corner"]}, one line of each edge, a corner')
        need(row['inset'] <= row['corner'], 'table look: the filling begins inside the corner')
        if patterned and row['fill']:
            wide, high = png_size(os.path.join(folder, 'icons', row['fill'] + '.png'))
            need(1 <= wide <= 512 and 1 <= high <= 512, f'icons/{row["fill"]}.png: a pattern is at most 512 dots wide and high')
        need(len(row['corners']) == 12, 'table look: corners are four colours of red, green and blue: top left, top right, bottom left, bottom right')
        for column in ('ink', 'ink_heading', 'ink_dim'): need(len(row[column]) == 3, f'table look: {column} is red, green and blue')
        need(len(row['ink_shadow']) in (0, 3), 'table look: ink_shadow is red, green and blue, or empty')


#: what a menu can say happened (format.md, the table `menu_sounds`)
EVENTS = 'move', 'ok', 'refused', 'back', 'used', 'worn'


def menu_sounds(folder, tables):
    """The table `menu_sounds` against the files in sounds/: plain WAV of 16 bits, one or two channels, as FFSeraph plays them."""
    t = tables.get('menu_sounds')
    if t is None: return
    for column in ('event', 'sound'): need(t['kinds'].get(column) == ('text',), f'table menu_sounds: column {column} must be text')
    told = [r['event'] for r in t['rows']]
    for event in told: need(event in EVENTS, f'table menu_sounds: {event!r} is nothing a menu says ({", ".join(EVENTS)})')
    need(len(set(told)) == len(told), 'table menu_sounds: an event has one sound')
    for name in sorted({r['sound'] for r in t['rows']}):
        need(FILE.match(name + '.wav') and not FFD_NAMES.match(name + '.wav'), f'table menu_sounds: {name!r} is not a name of a module')
        path = os.path.join(folder, 'sounds', name + '.wav'); need(os.path.isfile(path), f'table menu_sounds: sounds/{name}.wav is not there')
        with open(path, 'rb') as f: b = f.read()
        need(len(b) > 44 and b[:4] == b'RIFF' and b[8:16] == b'WAVEfmt ' and struct.unpack_from('<I', b, 4)[0] == len(b) - 8, f'sounds/{name}.wav is not a WAV file')
        kind, channels, rate, _bytes, step, bits = struct.unpack_from('<HHIIHH', b, 20)
        need(struct.unpack_from('<I', b, 16)[0] == 16 and b[36:40] == b'data' and struct.unpack_from('<I', b, 40)[0] == len(b) - 44, f'sounds/{name}.wav: one part that says how it is written, one of samples, nothing else')
        need(kind == 1 and bits == 16 and channels in (1, 2) and step == 2 * channels and 8000 <= rate <= 48000 and (len(b) - 44) % step == 0, f'sounds/{name}.wav must be plain samples of 16 bits, one or two channels, 8,000 to 48,000 a second')


def story(folder, tables):
    """The files in story/ and the table `story` that says what each is: both or neither, each file once."""
    path = os.path.join(folder, 'story')
    there = sorted(os.listdir(path)) if os.path.isdir(path) else []
    t = tables.get('story')
    need((t is None) == (not there), 'the folder story/ and the table story come together')
    if t is None: return
    need({c: t['kinds'].get(c) for c in ('what', 'number', 'variant', 'file')} == {'what': ('text',), 'number': ('u16',), 'variant': ('u16',), 'file': ('text',)}, 'table story: the columns are what (text), number (u16), variant (u16) and file (text)')
    need(len({(r['what'], r['number'], r['variant']) for r in t['rows']}) == len(t['rows']), 'table story: something is there twice')
    need(sorted(r['file'][6:] for r in t['rows'] if r['file'].startswith('story/')) == there, 'table story: it names every file of story/ once, and no other')
    for r in t['rows']:                                         # a sheet the maps have already lies there only
        need(r['file'].startswith('story/') or r['file'].startswith('tilesets/') and os.path.isfile(os.path.join(folder, r['file'])), f'table story: {r["file"]} is not a file of story/ or tilesets/')


def figures(folder, tables, start):
    """The table `figures` against the sheets in figures/, and who walks at the start of a module that names a map."""
    t = tables.get('figures')
    if t is not None:
        for column, kind in FIGURE_COLUMNS.items():
            need(t['kinds'].get(column) == kind, f'table figures: column {column} must be {":".join(kind)}')
        need(len({row['name'] for row in t['rows']}) == len(t['rows']), 'table figures: a name is there twice')
        for n, row in enumerate(t['rows']):
            name = row['name']
            need(FILE.match(name + '.png') and not FFD_NAMES.match(name + '.png'), f'table figures row {n}: {name!r} is not a name of a module')
            path = os.path.join(folder, 'figures', name + '.png')
            need(os.path.isfile(path), f'table figures row {n}: figures/{name}.png is not there')
            need(png_size(path) in (FIGURE_SHEET, tuple(2 * v for v in FIGURE_SHEET)), 'figures/%s.png is %d x %d: a sheet of a character is %d x %d (or twice that both ways), laid out as Dimensions lays its own (format.md)' % (name, *png_size(path), *FIGURE_SHEET))
            need(row['walk'] and all(v < FIGURE_WALK for v in row['walk']) and row['ticks'] >= 1, f'table figures row {n}: walk names the columns 0 stands, 1 step, 2 other step, 3 and 4 further pictures of a thing, and ticks is at least 1')
        need(not {'cell_w', 'cell_h', 'foot_x', 'foot_y'} & set(t['kinds']), 'table figures: the columns cell_w, cell_h, foot_x and foot_y are from the first sheets of four rows; build the module again')
    worn = tables.get('outfits')
    if worn is not None:                                        # who looks how in which job
        need(worn['kinds'].get('character') == ('ref', 'characters') and worn['kinds'].get('figure') == ('ref', 'figures') and worn['kinds'].get('job', ('',))[0] == 'ref', 'table outfits: the columns character (ref:characters), job (a ref to the table of the jobs) and figure (ref:figures)')
        need(all(None not in (r['character'], r['job'], r['figure']) for r in worn['rows']), 'table outfits: a row names a character, a job and a figure')
        need(len({(r['character'], r['job']) for r in worn['rows']}) == len(worn['rows']), 'table outfits: somebody has two figures for one job')
    if start is not None and 'map' in start:                    # somebody must walk on it
        who = tables.get('characters')
        need(t is not None and who is not None and who['kinds'].get('figure') == ('ref', 'figures'), 'a module that begins on a map needs the tables figures and characters, with a column characters.figure (ref:figures)')
        need(start['party'] and who['rows'][start['party'][0]]['figure'] is not None, 'the first character of start.party has no figure to walk with')


def table(name, t, known):
    """A table as written, checked and with its kinds worked out."""
    need(isinstance(t, dict) and t.get('table') == name, f'table {name}: its file names another table')
    source = t.get('source')
    need(isinstance(source, dict) and (source.get('game'), source.get('edition')) in known and isinstance(source.get('from'), str) and source['from'],
         f'table {name}: source must name a game and edition of the manifest and where the rows come from')
    columns = t.get('columns')
    need(isinstance(columns, dict) and columns, f'table {name} has no columns')
    kinds = {}
    for column, text in columns.items():
        need(NAME.match(column), f'table {name}: column {column}: small letters, digits and _')
        kinds[column] = kind_of(text)
    rows = t.get('rows')
    need(isinstance(rows, list) and len(rows) < NOBODY, f'table {name}: rows must be a list of fewer than {NOBODY}')
    for n, row in enumerate(rows):
        need(isinstance(row, dict) and set(row) == set(kinds), f'table {name} row {n}: a row has every column once and no other')
        for column, kind in kinds.items(): value(f'{name} row {n}, {column}', row[column], kind)
    return {'name': name, 'source': source, 'kinds': kinds, 'rows': rows}


def value(where, v, kind):
    if kind[0] in NUMBERS:
        _, _, least, most = NUMBERS[kind[0]]
        need(type(v) is int and least <= v <= most, f'{where}: {v!r} is not a {kind[0]}')
    elif kind[0] == 'text': need(isinstance(v, str) and '\0' not in v, f'{where}: a text without a zero byte')
    elif kind[0] == 'ref': need(v is None or type(v) is int, f'{where}: the number of a row, or null')
    else:
        need(isinstance(v, list) and len(v) < 2 ** 16, f'{where}: a list')
        for x in v:
            need(x is not None or kind[1] == 'ref', f'{where}: null in a list of numbers')
            if x is not None: value(where, x, kind[1:])


# ---------------------------------------------------------------------------------------------- packed
def pack(tables):
    """The packed tables: header, list of tables, lists of columns, the columns, texts. Little-endian, every part at a multiple of 4."""
    order = sorted(tables)
    pool, places = bytearray(b'\0'), {'': 0}

    def text(s):
        if s not in places: places[s] = len(pool); pool.extend(s.encode('utf-8') + b'\0')
        return places[s]

    def padded(b): return bytes(b) + b'\0' * (-len(b) % 4)

    def numbers(kind, values):
        letter = 'H' if kind[0] == 'ref' else NUMBERS[kind[0]][0]
        return struct.pack(f'<{len(values)}{letter}', *[NOBODY if v is None else v for v in values])
    head = 24 + 16 * len(order)
    at = head + sum(20 * len(tables[n]['kinds']) for n in order)
    lists, parts, columns_at = [], [], head
    directory = bytearray()
    for name in order:
        t = tables[name]; rows = t['rows']
        directory += struct.pack('<IIII', text(name), len(t['kinds']), len(rows), columns_at)
        columns_at += 20 * len(t['kinds'])
        for column, kind in t['kinds'].items():
            values = [r[column] for r in rows]; second = 0
            if kind[0] == 'text': data = struct.pack(f'<{len(rows)}I', *[text(v) for v in values])
            elif kind[0] == 'list':
                starts, flat = [0], []
                for v in values: flat += v; starts.append(len(flat))
                data = struct.pack(f'<{len(starts)}I', *starts); extra = padded(numbers(kind[1:], flat))
            else: data = numbers(kind, values)
            data = padded(data)
            first = at; at += len(data); parts.append(data)
            if kind[0] == 'list': second = at; at += len(extra); parts.append(extra)
            target = kind[-1] if kind[0] == 'ref' or kind[:2] == ('list', 'ref') else None
            lists.append(struct.pack('<IBBHIII', text(column), KINDS.index(kind[0]), KINDS.index(kind[1]) if kind[0] == 'list' else 0,
                                     order.index(target) if target else NOBODY, first, second, len(values if kind[0] != 'list' else flat)))
    pool = padded(pool)
    body = bytes(directory) + b''.join(lists) + b''.join(parts)
    size = 24 + len(body) + len(pool)
    return MAGIC + struct.pack('<HHIIII', VERSION, 0, size, len(order), 24 + len(body), len(pool)) + body + pool


def read(b):
    """{table: {'kinds': ..., 'rows': [...]}} of packed tables. Every byte must belong to exactly one part, and what fills a part up must be zero."""
    need(len(b) >= 24 and b[:4] == MAGIC, 'these are not packed tables of a module')
    version, zero, size, many, pool_at, pool_size = struct.unpack_from('<HHIIII', b, 4)
    need(version == VERSION and zero == 0, f'version {version} is not read here')
    need(size == len(b) and pool_at + pool_size == size and pool_at % 4 == 0, 'the sizes in the header do not fit the file')
    taken = [(0, 24), (pool_at, size)]

    def part(at, count):
        need(at % 4 == 0 and at + count <= pool_at, 'a part lies outside the file'); end = at + count + (-count % 4)
        need(not any(b[at + count:end]), 'what fills a part up is not zero'); taken.append((at, end)); return at

    def text(at):
        need(at < pool_size, 'a text lies outside the texts'); end = b.index(b'\0', pool_at + at)
        try: return b[pool_at + at:end].decode('utf-8')
        except UnicodeDecodeError: raise Wrong('a text is not UTF-8') from None
    need(pool_size >= 4 and b[pool_at] == 0 and b[size - 1] == 0, 'the texts must begin with the empty text and end with a zero')
    part(24, 16 * many)
    names, raw = [], []
    for k in range(many):
        name, columns, rows, at = struct.unpack_from('<IIII', b, 24 + 16 * k)
        names.append(text(name)); raw.append((columns, rows, part(at, 20 * columns)))
    need(names == sorted(set(names)), 'the tables are not in order, or one is there twice')
    out = {}
    for name, (columns, rows, at) in zip(names, raw):
        kinds, data = {}, {}
        for c in range(columns):
            cname, k, inner, target, first, second, count = struct.unpack_from('<IBBHIII', b, at + 20 * c)
            need(k < len(KINDS) and inner < len(KINDS), 'unknown kind of column')
            kind = (KINDS[k],)
            if kind[0] == 'list': need(KINDS[inner] in NUMBERS or KINDS[inner] == 'ref', 'a list holds numbers or refs'); kind += (KINDS[inner],)
            else: need(inner == 0, 'a column that is no list names a kind of elements')
            if kind[-1] == 'ref': need(target < many, 'a ref leads to no table'); kind += (names[target],)
            else: need(target == NOBODY, 'a column that is no ref names a table')

            def numbers(kind, at, count):
                letter, wide = ('H', 2) if kind[0] == 'ref' else NUMBERS[kind[0]][:2]
                values = struct.unpack_from(f'<{count}{letter}', b, part(at, wide * count))
                return [None if kind[0] == 'ref' and v == NOBODY else v for v in values]
            if kind[0] == 'text': need(count == rows and second == 0, 'a column of texts has another length'); values = [text(v) for v in struct.unpack_from(f'<{rows}I', b, part(first, 4 * rows))]
            elif kind[0] == 'list':
                starts = struct.unpack_from(f'<{rows + 1}I', b, part(first, 4 * rows + 4))
                need(starts[0] == 0 and starts[-1] == count and all(x <= y for x, y in zip(starts, starts[1:])), 'the starts of a column of lists are out of order')
                flat = numbers(kind[1:], second, count); values = [flat[x:y] for x, y in zip(starts, starts[1:])]
            else: need(count == rows and second == 0, 'a column has another length'); values = numbers(kind, first, rows)
            cname = text(cname); need(cname not in kinds, 'a column is there twice'); kinds[cname] = kind; data[cname] = values
        out[name] = {'kinds': kinds, 'rows': [{c: data[c][r] for c in kinds} for r in range(rows)]}
    for name, t in out.items():                             # a ref names a row that is there
        for column, kind in t['kinds'].items():
            if kind[-2:-1] != ('ref',): continue
            many_rows = len(out[kind[-1]]['rows'])
            for row in t['rows']:
                for v in (row[column] if kind[0] == 'list' else [row[column]]): need(v is None or v < many_rows, 'a ref names a row that is not there')
    taken.sort(); end = 0
    for a, z in taken:
        need(a == end, f'bytes {end:X}h to {a:X}h belong to nothing' if a > end else f'two parts share byte {a:X}h'); end = z
    need(end == size, 'bytes after the last part')
    return out


def same(tables, packed):
    return all(packed[n]['kinds'] == t['kinds'] and packed[n]['rows'] == t['rows'] for n, t in tables.items()) and set(packed) == set(tables)


# ---------------------------------------------------------------------------------------------- self-test
def self_test():
    import copy, shutil, tempfile
    m, tables = load(EXAMPLE); b = pack(tables)
    assert same(tables, read(b)), 'the example does not come back as written'
    for at in range(0, len(b), 97):                         # damage is noticed or changes what is read; never an error of the program
        bad = bytearray(b); bad[at] ^= 0x41
        try: read(bytes(bad))
        except Wrong: pass
        except (struct.error, ValueError, UnicodeDecodeError, IndexError) as e: raise AssertionError(f'damage at {at} was not handled: {e!r}')
    wrongs = 0
    with open(os.path.join(EXAMPLE, 'module.json'), encoding='utf-8') as f: card = json.load(f)
    with open(os.path.join(EXAMPLE, card['tables']['items']), encoding='utf-8') as f: items = json.load(f)

    def fits(edit):
        folder = tempfile.mkdtemp()
        try: shutil.copytree(EXAMPLE, folder, dirs_exist_ok=True); edit(folder); load(folder)
        finally: shutil.rmtree(folder)

    def tried(change_card=None, change_items=None, add=None, edit=None):
        nonlocal wrongs
        folder = tempfile.mkdtemp()
        try:
            shutil.copytree(EXAMPLE, folder, dirs_exist_ok=True)
            c, t = copy.deepcopy(card), copy.deepcopy(items)
            if change_card: change_card(c)
            if change_items: change_items(t)
            with open(os.path.join(folder, 'module.json'), 'w', encoding='utf-8') as f: json.dump(c, f)
            with open(os.path.join(folder, card['tables']['items']), 'w', encoding='utf-8') as f: json.dump(t, f)
            if add:
                os.makedirs(os.path.dirname(os.path.join(folder, add)), exist_ok=True)
                with open(os.path.join(folder, add), 'wb') as f: f.write(b'made up')
            if edit: edit(folder)
            try: load(folder)
            except Wrong: wrongs += 1
            else: raise AssertionError('a wrong module passed')
        finally: shutil.rmtree(folder)
    tried(lambda c: c.update(format='module/2'))
    tried(lambda c: c['ruleset'].update(turns='made-up'))
    tried(lambda c: c['ruleset'].update(abilities=[]))
    tried(lambda c: c['ruleset']['party'].update(active=0))
    tried(lambda c: c['ruleset'].update(unknown_slot='x'))
    tried(lambda c: c['cheats'].update(godmode=True))
    tried(lambda c: c['start'].update(party=[99]))
    tried(lambda c: c['tables'].pop('items'))
    tried(lambda c: c['ruleset'].update(equipment='ff8-weapons'))      # Materia without sockets, and two scales
    tried(lambda c: c['ruleset'].update(resources=['items']))           # nothing offers MP
    tried(lambda c: c['ruleset'].update(turns='ff8-atb'))               # two scales
    tried(lambda c: c['ruleset'].update(menus=['junction', 'save']))    # a page whose system is not in the ruleset
    tried(None, lambda t: t['rows'][0].update(price=-1))
    tried(None, lambda t: t['rows'][0].pop('name'))
    tried(None, lambda t: t['source'].update(edition='another'))
    tried(None, lambda t: t['columns'].update(price='float'))
    for name in ('figures/fldchr13_0.png', 'tilesets/mc80_0.png', 'maps/mpk0_0.dat', 'figures/Cloud.png', 'figures/two words.png', 'pictures/cloud.png', 'cloud.png', 'maps/nmkin_1.map'):
        tried(add=name)                                     # names of Dimensions' files, other letters, a folder or place a module has not
    for name in ('figures/cloud.png', 'tilesets/md1stin-1.png', 'music/bombing-mission.ogg', 'monsters/guard-scorpion.png'):
        folder = tempfile.mkdtemp()
        try:
            shutil.copytree(EXAMPLE, folder, dirs_exist_ok=True); os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
            with open(os.path.join(folder, name), 'wb') as f: f.write(b'made up')
            load(folder)                                    # the module's own names pass
        finally: shutil.rmtree(folder)
    # --- figures: a sheet that is not laid out as Dimensions', a walk past its columns, the columns of the first sheets, nobody to walk
    def figure_row(**change):
        def edit(folder):
            path = os.path.join(folder, 'tables', 'figures.json')
            with open(path, encoding='utf-8') as f: t = json.load(f)
            t['rows'][0].update(change)
            with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
        return edit

    def old_columns(folder):
        path = os.path.join(folder, 'tables', 'figures.json')
        with open(path, encoding='utf-8') as f: t = json.load(f)
        t['columns']['cell_w'] = 'u16'; t['rows'][0]['cell_w'] = 32
        with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)

    def nobody(folder):
        path = os.path.join(folder, 'tables', 'characters.json')
        with open(path, encoding='utf-8') as f: t = json.load(f)
        t['rows'][0]['figure'] = None
        with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
    def small(folder): shutil.copyfile(os.path.join(folder, 'tilesets', 'room-1.png'), os.path.join(folder, 'figures', 'walker.png'))
    for edit in (small, figure_row(walk=[1, 0, 5]), figure_row(walk=[]), figure_row(ticks=0), old_columns,
                 figure_row(name='nobody'), figure_row(name='fldchr13_0'), nobody, lambda folder: os.remove(os.path.join(folder, 'figures', 'walker.png'))):
        tried(edit=edit)
    # --- a look: its pictures must be there, the frame of the size its corner says, the colours whole
    def look_row(**change):
        def edit(folder):
            path = os.path.join(folder, 'tables', 'look.json')
            with open(path, encoding='utf-8') as f: t = json.load(f)
            t['rows'][0].update(change)
            with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
        return edit
    for edit in (look_row(corner=2), look_row(inset=4), look_row(corners=[1, 2, 3]), look_row(ink=[1, 2]), look_row(ink_shadow=[1]), look_row(hand='nothing'), look_row(frame='fldchr13_0'),
                 lambda folder: os.remove(os.path.join(folder, 'icons', 'frame.png'))):
        tried(edit=edit)
    # --- a pattern in the window and more looks than one: both may be, each with its pictures and its own name
    def looks(*more, **first):
        def edit(folder):
            path = os.path.join(folder, 'tables', 'look.json')
            with open(path, encoding='utf-8') as f: t = json.load(f)
            t['columns']['fill'] = 'text'; t['rows'][0].update({'fill': 'fill', **first}); t['rows'] += [{**t['rows'][0], 'name': 'Another', **m} for m in more]
            shutil.copyfile(os.path.join(folder, 'icons', 'frame.png'), os.path.join(folder, 'icons', 'fill.png'))
            with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
        return edit
    for edit in (looks(), looks({}), looks(fill=''), looks({'fill': ''}, {'name': 'A third'})): fits(edit)
    for edit in (looks({}, {}), looks(fill='nothing'), looks({'frame': 'nothing'}), looks({'corner': 2})): tried(edit=edit)
    # --- the menu's sounds: known events, one each, files that are there and are plain WAV
    def sound_row(k, **change):
        def edit(folder):
            path = os.path.join(folder, 'tables', 'menu_sounds.json')
            with open(path, encoding='utf-8') as f: t = json.load(f)
            t['rows'][k].update(change)
            with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
        return edit

    def sound_file(change):
        def edit(folder):
            path = os.path.join(folder, 'sounds', 'back.wav')
            with open(path, 'rb') as f: b = bytearray(f.read())
            with open(path, 'wb') as f: f.write(change(b))
        return edit
    def with_byte(at, v): return lambda b: b[:at] + bytes([v]) + b[at + 1:]
    for edit in (sound_row(0, event='thunder'), sound_row(1, event='move'), sound_row(3, sound='nothing'), sound_row(3, sound='../back'), lambda folder: os.remove(os.path.join(folder, 'sounds', 'used.wav')),
                 sound_file(lambda b: b[:-2]), sound_file(with_byte(34, 8)), sound_file(with_byte(20, 2)), sound_file(with_byte(22, 3)), sound_file(lambda b: b'')):
        tried(edit=edit)
    # --- what a provider reads: a table of the ruleset's that is gone, a column that is gone, a column of another kind
    def table_edit(name, change):
        def edit(folder):
            path = os.path.join(folder, 'tables', name + '.json')
            with open(path, encoding='utf-8') as f: t = json.load(f)
            change(t)
            with open(path, 'w', encoding='utf-8') as f: json.dump(t, f)
        return edit

    def without(column):
        def change(t):
            del t['columns'][column]
            for row in t['rows']: del row[column]
        return change

    def another_kind(t):
        t['columns']['defence'] = 'u16'
    tried(lambda c: c['tables'].pop('curves'))
    for edit in (table_edit('weapons', without('attack')), table_edit('characters', without('exp_curve')), table_edit('armour', another_kind)): tried(edit=edit)
    # --- who looks how in which job
    def worn(*rows, job=('ref', 'jobs')): return {'outfits': {'kinds': {'character': ('ref', 'characters'), 'job': job, 'figure': ('ref', 'figures')}, 'rows': [dict(zip(('character', 'job', 'figure'), r)) for r in rows]}}
    figures(EXAMPLE, worn((0, 1, 0), (0, 2, 0)), None)
    for bad in (worn((0, 1, 0), (0, 1, 0)), worn((0, None, 0)), worn((0, 1, 0), job=('u8',))):
        try: figures(EXAMPLE, bad, None)
        except Wrong: wrongs += 1
        else: raise AssertionError('a wrong table outfits was taken')
    # --- maps: the example's room, wrong ones, and damage to the packed form
    with open(os.path.join(EXAMPLE, 'maps', 'room.json'), encoding='utf-8') as f: room = json.load(f)
    packed = map_pack(map_written('room', room, EXAMPLE))
    assert map_read(packed) == {k: v for k, v in room.items() if k != 'map'}, 'the room does not come back as written'
    with open(os.path.join(EXAMPLE, 'maps', 'room.map'), 'rb') as f: assert f.read() == packed, 'maps/room.map of the example is not the packed room.json'
    wrong_maps = 0

    def tried_map(change):
        nonlocal wrong_maps
        m = copy.deepcopy(room); change(m)
        try: map_written('room', m, EXAMPLE)
        except Wrong: wrong_maps += 1
        else: raise AssertionError('a wrong map passed')
    tried_map(lambda m: m['start'].update(x=0))                              # the start on a wall
    tried_map(lambda m: m['start'].update(facing='north'))
    tried_map(lambda m: m['layers'][0]['tiles'][2].__setitem__(2, 256))      # a tile of a sheet the map has not
    tried_map(lambda m: m['layers'][0]['tiles'].pop())                       # a row short
    tried_map(lambda m: m['walls'].__setitem__(1, '#..?...#'))               # a sign that is not known
    tried_map(lambda m: m['walls'].__setitem__(1, '#..f...#'))               # all four sides open is written "."
    sided = copy.deepcopy(room); sided['walls'][1] = sided['walls'][1][:2] + 'e+0' + sided['walls'][1][5:]      # sides, open whatever the sides say, no side open
    map_written('room', sided, EXAMPLE); again = map_read(map_pack(sided))
    assert again['walls'] == sided['walls'] and len(map_pack(sided)) == len(packed), 'a map with sides does not come back the same'
    for mark in (3, 15, 31, 255):                                            # bytes of a packed map that are no sign
        bad = bytearray(map_pack(sided)); bad[bad.rindex(bytes([WALLS['+']]))] = mark
        try: map_read(bytes(bad))
        except Wrong: wrong_maps += 1
        else: raise AssertionError('a mark that is no sign passed')
    tried_map(lambda m: m['layers'].reverse())                               # over the figures before under them
    tried_map(lambda m: m.update(sheets=['room-9']))                         # a sheet that is not in tilesets/
    tried_map(lambda m: m.update(sheets=['mc80_0']))                         # a name of Dimensions
    tried_map(lambda m: m.update(dots=24))
    tried_map(lambda m: m.update(weather='rain'))
    tried_map(lambda m: m['front'].pop())                                    # a line short
    tried_map(lambda m: m['front'].__setitem__(1, '....4...'))               # a sign that is not known
    tried_map(lambda m: m.update(front=['........'] * 6))                    # no mark at all is written by leaving the entry out
    tried_map(lambda m: m['layers'][0].update(top=True))                     # on top and under the figures at once
    tried_map(lambda m: m['layers'][1].update(top=False))
    tried_map(lambda m: m['layers'][1].update(light=True))                   # light, and not on top
    plain = copy.deepcopy(room); del plain['front']; del plain['layers'][2]
    assert map_pack(plain)[26:28] == b'\0\0' and map_read(map_pack(plain)) == {k: v for k, v in plain.items() if k != 'map'}, 'a map without the marks is packed as before they were known'
    # a map that goes round, with a second level; what is wrong about either; damage to its packed form
    tall = copy.deepcopy(room); size = tall['size']; blank = ['.' * size[0]] * size[1]; mark = lambda sign: [sign + '.' * (size[0] - 1)] + blank[1:]
    tall.update(round='x', view='free', beyond=1, lifts=mark('1'), levels=[{'walls': blank, 'front': mark('3'), 'lifts': mark('0'), 'round': 'y'}, {'walls': blank}]); tall['layers'][0].update(round='xy', pace=[8, 16])
    twice = map_pack(map_written('room', tall, EXAMPLE)); assert map_read(twice) == {k: v for k, v in tall.items() if k != 'map'}, 'a map that goes round, with levels, does not come back as written'
    for change in (dict(round='z'), dict(view='wide'), dict(beyond=0), dict(beyond=9 << 8), dict(levels=[]), dict(levels=[{}]), dict(levels=[{'walls': blank[1:]}]), dict(levels=[{'walls': blank, 'name': 'roof'}]), dict(levels=[{'walls': blank, 'round': 'x'}]), dict(levels=[{'walls': blank, 'round': 'z'}]), dict(levels=[{'walls': blank}] * 4),
                   dict(lifts=mark('0')), dict(lifts=mark('3')), dict(lifts=blank)):
        tried_map(lambda m: (m.clear(), m.update(copy.deepcopy(tall)), m.update(change)))
    tried_map(lambda m: m.update(lifts=mark('1')))                           # a lift, and one level
    for change in (dict(round=''), dict(pace=[16, 16]), dict(pace=[8])): tried_map(lambda m: m['layers'][0].update(change))
    # what lies behind everything, and tiles that move
    sea = copy.deepcopy(tall); sea.update(behind={'colour': [0, 9, 255], 'picture': 'sea', 'pictures': 4, 'ticks': 15, 'pace': [16, 8], 'drift': [1, -1]}, moving=[[1, 2, 14, 0], [3, 3, 30, 1]])
    far = map_pack(map_written('room', sea)); assert map_read(far) == {k: v for k, v in sea.items() if k != 'map'}, 'a map with something behind it does not come back as written'
    for part in ({'colour': [1, 2, 3]}, {'picture': 'sky'}, {'picture': 'sky', 'pace': [0, 0]}): one = {**room, 'behind': part}; assert map_read(map_pack(map_written('room', one))) == {k: v for k, v in one.items() if k != 'map'}, f'{part} does not come back as written'
    for change in (dict(behind={}), dict(behind={'colour': [0, 0, 0]}), dict(behind={'colour': [1, 2]}), dict(behind={'pace': [1, 1]}), dict(behind={'picture': 'Sky'}), dict(behind={'picture': 'sky', 'pictures': 2}), dict(behind={'picture': 'sky', 'pictures': 1, 'ticks': 3}),
                   dict(behind={'picture': 'sky', 'pace': [16, 16]}), dict(behind={'picture': 'sky', 'drift': [0, 200]}), dict(behind={'picture': 'sky', 'far': 1}), dict(moving=[]), dict(moving=[[1, 2, 14]]), dict(moving=[[0, 2, 14, 0]]), dict(moving=[[1, 1, 14, 0]]),
                   dict(moving=[[250, 7, 14, 0]]), dict(moving=[[1, 2, 0, 0]]), dict(moving=[[1, 2, 14, 2]]), dict(moving=[[3, 2, 14, 0], [1, 2, 14, 0]]), dict(moving=[[1 << 12, 2, 14, 0]])):
        tried_map(lambda m: m.update(change))
    tried_map(lambda m: m.update(behind={'picture': 'sky'}))                 # the picture is not there
    for whole in (packed, twice, far):
        for at in range(len(whole)):
            for flip in (0x01, 0x80, 0xFF):
                bad = bytearray(whole); bad[at] ^= flip
                try: map_read(bytes(bad))
                except Wrong: pass
        for n in range(len(whole)):
            try: map_read(whole[:n])
            except Wrong: pass
            else: raise AssertionError('a cut-off map passed')
    doors_of = os.path.join(os.path.dirname(EXAMPLE), 'example-ways'); load(doors_of); wrong_ways = 0
    with open(os.path.join(doors_of, 'tables', 'exits.json'), encoding='utf-8') as f: ways_ = json.load(f)
    for column, v in (('way', 3), ('map', 9), ('to_map', 5), ('to_map', -2), ('level', 1), ('to_level', 1), ('level', -2), ('wide', 0), ('facing_to', 5), ('there', 2), ('x', None), ('to_y', 'gone')):
        t = copy.deepcopy(ways_)
        if v == 'gone': t['columns'].pop(column); [r.pop(column) for r in t['rows']]
        else: t['columns'][column] = 'i32'; [r.setdefault(column, 0) for r in t['rows']]; t['rows'][1][column] = v
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(doors_of, tmp, dirs_exist_ok=True)
            with open(os.path.join(tmp, 'tables', 'exits.json'), 'w', encoding='utf-8') as f: json.dump(t, f)
            try: load(tmp)
            except Wrong: wrong_ways += 1
            else: raise AssertionError(f'a wrong way passed: {column} {v}')
    with open(os.path.join(doors_of, 'tables', 'songs.json'), encoding='utf-8') as f: songs_ = json.load(f)
    wrong_songs = 0
    for column, v in (('file', 'nothing.wav'), ('file', 'a-town.wav'), ('number', 11), ('repeats', 2), ('loop_first', 5000), ('loop_last', 900), ('loop_first', -2), ('old_first', 4000), ('song', 'ten')):
        t = copy.deepcopy(songs_)
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(doors_of, tmp, dirs_exist_ok=True); name = 'songs'
            if column == 'song':
                name = 'maps'
                with open(os.path.join(tmp, 'tables', 'maps.json'), encoding='utf-8') as f: t = json.load(f)
                t['columns']['song'] = 'text'; [r.update(song=v) for r in t['rows']]
            else:
                if isinstance(v, int): t['columns'][column] = 'i32'
                t['rows'][0][column] = v
            with open(os.path.join(tmp, 'tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f)
            try: load(tmp)
            except Wrong: wrong_songs += 1
            else: raise AssertionError(f'a wrong song passed: {column} {v}')
    for damage in (lambda b: b[:20], lambda b: b'RIFX' + b[4:], lambda b: b[:34] + b'\x08\x00' + b[36:], lambda b: b[:44]):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(doors_of, tmp, dirs_exist_ok=True); path = os.path.join(tmp, 'music', 'open-land.wav')
            with open(path, 'rb') as f: whole = f.read()
            with open(path, 'wb') as f: f.write(damage(whole))
            try: load(tmp)
            except Wrong: wrong_songs += 1
            else: raise AssertionError('a damaged song passed')
    ridden = os.path.join(os.path.dirname(EXAMPLE), 'example-vehicles'); load(ridden); wrong_vehicles = 0
    for name, column, v in (('vehicles', 'gets_in', 3), ('vehicles', 'gets_out', 2), ('vehicles', 'quick', 0), ('vehicles', 'quick', 9), ('vehicles', 'becomes', 1), ('vehicles', 'song', -2), ('vehicles', 'map', 9), ('vehicles', 'name', ''), ('vehicles', 'gets_in', 'gone'), ('vehicles', 'figure', None), ('vehicle_squares', 'by', 128),
                            ('vehicle_squares', 'out', 1 << 9), ('vehicle_squares', 'tile', 1), ('vehicle_squares', 'dives_to', None), ('vehicle_squares', 'by', 'gone'), ('exits', 'by', 128), ('exits', 'rides', 1), ('exits', 'rides', 2)):
        with open(os.path.join(ridden, 'tables', name + '.json'), encoding='utf-8') as f: t = json.load(f)
        if v == 'gone': t['columns'].pop(column); [r.pop(column) for r in t['rows']]
        else: kind = t['columns'][column]; t['columns'][column] = kind if ':' in kind or kind == 'text' else 'i32'; t['rows'][2 if column == 'dives_to' else 1][column] = v
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ridden, tmp, dirs_exist_ok=True)
            with open(os.path.join(tmp, 'tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f)
            try: load(tmp)
            except Wrong: wrong_vehicles += 1
            else: raise AssertionError(f'a wrong vehicle passed: {name}.{column} {v}')
    lived_in = os.path.join(os.path.dirname(EXAMPLE), 'example-people'); load(lived_in); wrong_people = 0
    for name, column, v in (('people', 'facing', 4), ('people', 'moves', 2), ('people', 'pause', 0), ('people', 'pace', 0), ('people', 'heals', 8), ('people', 'says', [99]), ('people', 'figure', 9), ('people', 'keeps', [126]), ('people', 'map', None), ('people', 'x', 5000), ('people', 'x', 'gone'), ('chests', 'mark', -1),
                            ('people', 'opens_shop', 999), ('people', 'opens_shop', -2),
                            ('chests', 'count', 0), ('chests', 'number', -2), ('chests', 'solid', 2), ('chests', 'opened', 300), ('chests', 'y', 'gone')):
        with open(os.path.join(lived_in, 'tables', name + '.json'), encoding='utf-8') as f: t = json.load(f)
        if v == 'gone': t['columns'].pop(column); [r.pop(column) for r in t['rows']]
        else: [r.setdefault(column, 0) for r in t['rows']]; kind = t['columns'].get(column, 'i32'); t['columns'][column] = kind if ':' in kind else 'i32'; t['rows'][1][column] = v          # one the example does not have is put in
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(lived_in, tmp, dirs_exist_ok=True)
            with open(os.path.join(tmp, 'tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f)
            try: load(tmp)
            except Wrong: wrong_people += 1
            else: raise AssertionError(f'somebody wrong passed: {name}.{column} {v}')
    wrong_fights = 0
    for column, v in (('mark', -1), ('mark', 65536), ('battle', None), ('map', None), ('wide', 0), ('needs', 4000), ('asked', 2), ('facing', 4), ('says', [99]), ('figure', 9), ('x', 5000), ('y', 'gone'), ('battle', 'gone')):
        with open(os.path.join(EXAMPLE, 'tables', 'fights.json'), encoding='utf-8') as f: t = json.load(f)
        if v == 'gone': t['columns'].pop(column); [r.pop(column) for r in t['rows']]
        else: t['columns'][column] = t['columns'][column] if ':' in t['columns'][column] else 'i32'; t['rows'][1][column] = v
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(EXAMPLE, tmp, dirs_exist_ok=True)
            with open(os.path.join(tmp, 'tables', 'fights.json'), 'w', encoding='utf-8') as f: json.dump(t, f)
            try: load(tmp)
            except Wrong: wrong_fights += 1
            else: raise AssertionError(f'a wrong fight passed: {column} {v}')
    wrong_parties, sizes, begins = 0, {'active': 2, 'reserve': 1, 'parties': 2}, {'party': [1, 0]}
    def two(kinds=None, **change):
        rows = [{'name': 'One', 'members': [1, 0], 'back': [0, 1]}, {'name': 'Other', 'members': [-1, 2, 1], 'back': [0, 0, 1]}]; rows[1].update(change)
        return {'characters': {'rows': [{}] * 3}, 'parties': {'kinds': {'name': ('text',), 'members': ('list', 'i16'), 'back': ('list', 'u8'), **(kinds or {})}, 'rows': rows}}
    parties(two(), sizes, begins)
    for table_, sizes_, begins_ in ((two(members=[3]), sizes, begins), (two(members=[2, 2, 0]), sizes, begins), (two(members=[0, 1, 2, -1], back=[0] * 4), sizes, begins), (two(back=[0]), sizes, begins), (two(back=[0, 2, 0]), sizes, begins),
                    (two({'members': ('list', 'u8')}), sizes, begins), (two({'name': ('u8',)}), sizes, begins), (two(), {**sizes, 'parties': 3}, begins), (two(), sizes, {'party': [0, 1]})):
        try: parties(table_, sizes_, begins_)
        except Wrong: wrong_parties += 1
        else: raise AssertionError('a wrong party passed')
    print(f'self-test: the example has {len(tables)} tables and {sum(len(t["rows"]) for t in tables.values())} rows, packs into {len(b)} bytes and comes back the same; '
          f'{wrongs} wrong modules refused; damaged packs refused or read, never a fault; its map packs into {len(packed)} bytes and comes back the same, {wrong_maps} wrong maps refused; {wrong_ways} wrong ways between maps and {wrong_vehicles} wrong vehicles refused; {wrong_songs} wrong songs, {wrong_people} wrong people and chests, {wrong_fights} wrong fights and {wrong_parties} wrong parties refused')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('module', nargs='?', help='folder of a module')
    p.add_argument('--pack', metavar='OUT', help='write the packed tables')
    p.add_argument('--card', metavar='OUT', help='write the card FFSeraph reads')
    p.add_argument('--pack-maps', action='store_true', help='write maps/NAME.map beside every maps/NAME.json')
    p.add_argument('--read-map', metavar='FILE', help='read a packed map')
    p.add_argument('--read', metavar='FILE', help='read packed tables')
    p.add_argument('--self-test', action='store_true')
    a = p.parse_args()
    try:
        if a.self_test: self_test()
        elif a.read:
            with open(a.read, 'rb') as f: tables = read(f.read())
            for name, t in tables.items(): print(f'{name}: {len(t["rows"])} rows, columns ' + ', '.join(f'{c} {":".join(k)}' for c, k in t['kinds'].items()))
        elif a.read_map:
            with open(a.read_map, 'rb') as f: m = map_read(f.read())
            print(f'{m["size"][0]} x {m["size"][1]} squares of {m["dots"]} dots, sheets ' + ', '.join(m['sheets']) + f', {len(m["layers"])} layers ({sum(l["under"] for l in m["layers"])} under the figures), '
                  f'{sum(r.count("#") for r in m["walls"])} squares blocked, start {m["start"]["x"]},{m["start"]["y"]} facing {m["start"]["facing"]}')
        elif a.module:
            if a.pack_maps:                                 # first, so that the check below sees twins that agree
                where = os.path.join(a.module, 'maps')
                for file in sorted(os.listdir(where)) if os.path.isdir(where) else []:
                    if not file.endswith('.json'): continue
                    with open(os.path.join(where, file), encoding='utf-8') as f: one = map_written(file[:-5], json.load(f), a.module)
                    b = map_pack(one); need(map_read(b) == {k: v for k, v in one.items() if k != 'map'}, f'the packed map {file[:-5]} does not come back as written')
                    with open(os.path.join(where, file[:-5] + '.map'), 'wb') as f: f.write(b)
                    print(f'maps/{file[:-5]}.map: {len(b)} bytes, read back and equal')
            m, tables = load(a.module)
            print(f'{m["title"]} ({m["id"]}), ruleset {m["ruleset"]["name"]}: {len(tables)} tables, {sum(len(t["rows"]) for t in tables.values())} rows. Nothing wrong found.')
            if a.pack:
                b = pack(tables); need(same(tables, read(b)), 'the packed tables do not come back as written')
                with open(a.pack, 'wb') as f: f.write(b)
                print(f'{a.pack}: {len(b)} bytes, read back and equal')
            if a.card:
                with open(a.card, 'w', encoding='utf-8', newline='\n') as f: f.write(card(m))
                print(f'{a.card}: the card')
        else: p.error('give a module folder, --read FILE, --read-map FILE or --self-test')
    except Wrong as e:
        print(f'Wrong: {e}', file=sys.stderr); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
