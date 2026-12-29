#!/usr/bin/env python3
"""Check a game module (format module/1) and pack its tables into the form FFSeraph's neutral core reads. Stdlib only.

  python3 -B tools/module_check.py MODULE_FOLDER                 check: manifest, ruleset, tables, references, sources
  python3 -B tools/module_check.py MODULE_FOLDER --pack OUT.ffmd write the packed tables, read them back and compare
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


def load(folder):
    """(manifest, {table name: table}) of a folder, checked. Raises Wrong."""
    path = os.path.join(folder, 'module.json')
    need(os.path.isfile(path), 'there is no module.json')
    with open(path, encoding='utf-8') as f: m = json.load(f)
    need(m.get('format') == FORMAT, f'format must be {FORMAT}')
    need(isinstance(m.get('id'), str) and ID.match(m['id']), 'id: small letters, digits and hyphens, 2 to 63')
    for key in ('title', 'version'): need(isinstance(m.get(key), str) and m[key].strip(), f'{key} is missing')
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
            wanted += about['providers'][name].get('tables', [])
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
    start = m.get('start')
    if start is not None:
        need(isinstance(start, dict) and isinstance(start.get('party'), list), 'start.party: the members a new game begins with')
        if 'members' in tables:
            for v in start['party']: need(isinstance(v, int) and 0 <= v < len(tables['members']['rows']), f'start.party: there is no member {v}')
        need(len(start['party']) <= rules['party']['active'] + rules['party']['reserve'], 'start.party has more members than the party holds')
    return m, tables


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
        return b[pool_at + at:end].decode('utf-8')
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
            if kind[0] == 'list': kind += (KINDS[inner],)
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
    with open(os.path.join(EXAMPLE, card['tables']['things']), encoding='utf-8') as f: things = json.load(f)

    def tried(change_card=None, change_things=None, add=None):
        nonlocal wrongs
        folder = tempfile.mkdtemp()
        try:
            shutil.copytree(EXAMPLE, folder, dirs_exist_ok=True)
            c, t = copy.deepcopy(card), copy.deepcopy(things)
            if change_card: change_card(c)
            if change_things: change_things(t)
            with open(os.path.join(folder, 'module.json'), 'w', encoding='utf-8') as f: json.dump(c, f)
            with open(os.path.join(folder, card['tables']['things']), 'w', encoding='utf-8') as f: json.dump(t, f)
            if add:
                os.makedirs(os.path.dirname(os.path.join(folder, add)), exist_ok=True)
                with open(os.path.join(folder, add), 'wb') as f: f.write(b'made up')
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
    tried(lambda c: c['tables'].pop('things'))
    tried(lambda c: c['ruleset'].update(equipment='ff8-weapons'))      # Materia without sockets, and two scales
    tried(lambda c: c['ruleset'].update(resources=['things']))          # nothing offers MP
    tried(lambda c: c['ruleset'].update(turns='ff8-atb'))               # two scales
    tried(lambda c: c['ruleset'].update(menus=['junction', 'save']))    # a page whose system is not in the ruleset
    tried(None, lambda t: t['rows'][0].update(price=-1))
    tried(None, lambda t: t['rows'][0].pop('name'))
    tried(None, lambda t: t['source'].update(edition='another'))
    tried(None, lambda t: t['columns'].update(price='float'))
    for name in ('figures/fldchr13_0.png', 'tilesets/mc80_0.png', 'maps/mpk0_0.dat', 'figures/Cloud.png', 'figures/two words.png', 'pictures/cloud.png', 'cloud.png'):
        tried(add=name)                                     # names of Dimensions' files, other letters, a folder or place a module has not
    for name in ('figures/cloud.png', 'tilesets/md1stin-1.png', 'maps/nmkin_1.map', 'monsters/guard-scorpion.png'):
        folder = tempfile.mkdtemp()
        try:
            shutil.copytree(EXAMPLE, folder, dirs_exist_ok=True); os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
            with open(os.path.join(folder, name), 'wb') as f: f.write(b'made up')
            load(folder)                                    # the module's own names pass
        finally: shutil.rmtree(folder)
    print(f'self-test: the example has {len(tables)} tables and {sum(len(t["rows"]) for t in tables.values())} rows, packs into {len(b)} bytes and comes back the same; '
          f'{wrongs} wrong modules refused; damaged packs refused or read, never a fault')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('module', nargs='?', help='folder of a module')
    p.add_argument('--pack', metavar='OUT', help='write the packed tables')
    p.add_argument('--read', metavar='FILE', help='read packed tables')
    p.add_argument('--self-test', action='store_true')
    a = p.parse_args()
    try:
        if a.self_test: self_test()
        elif a.read:
            with open(a.read, 'rb') as f: tables = read(f.read())
            for name, t in tables.items(): print(f'{name}: {len(t["rows"])} rows, columns ' + ', '.join(f'{c} {":".join(k)}' for c, k in t['kinds'].items()))
        elif a.module:
            m, tables = load(a.module)
            print(f'{m["title"]} ({m["id"]}), ruleset {m["ruleset"]["name"]}: {len(tables)} tables, {sum(len(t["rows"]) for t in tables.values())} rows. Nothing wrong found.')
            if a.pack:
                b = pack(tables); need(same(tables, read(b)), 'the packed tables do not come back as written')
                with open(a.pack, 'wb') as f: f.write(b)
                print(f'{a.pack}: {len(b)} bytes, read back and equal')
        else: p.error('give a module folder, --read FILE or --self-test')
    except Wrong as e:
        print(f'Wrong: {e}', file=sys.stderr); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
