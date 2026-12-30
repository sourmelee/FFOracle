#!/usr/bin/env python3
"""The game's own tables of the module ff8 (module/1), written from your disc of Final Fantasy VIII (PlayStation, USA).

  python3 -B tools/ff8_module_tables.py --plan                # the tables and their columns; needs no disc
  python3 -B tools/ff8_module_tables.py DISC --out FOLDER     # FOLDER/tables/NAME.json, icons/ and sounds/ of the menus, and the line for module.json
  python3 -B tools/ff8_module_tables.py --made-up 1 --out FOLDER   # the same tables with made-up numbers, for tests; needs no disc

A table of the module is a table of the kernel under the name the schema gives it (schemas/ff8_psx.json), column for column, as in the module of VII
(tools/ff7_module_tables.py): nothing is reckoned or left out, so a rule of FFSeraph reads what the game's own routine reads, and the reference rules
(tools/ff8_junction.py, tools/ff8_use.py) run on the same numbers: `kernel` makes the kernel they read from the tables of a module, made up or real.
Three things stand together that the kernel keeps apart, because the game counts them in one row of numbers: the 116 `abilities` (seven parts, 800227F4),
the 199 `items` (two parts, and what the menu does with each from `mitem.bin`), and the spells, which get their row of `mmagic.bin` (`menu`).
What a new game begins with is `init.out` (`root/22`): eight characters, sixteen GFs, the rest as it is. The three of the dream (Laguna, Kiros, Ward) have no
record there: theirs is a copy of the first with their own weapon, which is what `rest` names for them at 40 to 42 [the copy is this module's choice, no rule of the game].
Names and help lines are the disc's words: the module is the owner's game and stays on his machine. Maps, figures and the manifest are written by FFOracle's
tools/ff8_module.py. Evidence: docs/games/ff8-psx.md, ff8-psx-junction.md, ff8-psx-menu-rules.md. Read-only on the disc.
"""
import argparse, json, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_module_tables as T7, ff8_junction as J, ff8_menu, ff8_psx as X, ff8_sound, ff8_tables, ff8_trade, module_ways, spu

GAME = 'Final Fantasy VIII'
SCHEMA = 'schemas/ff8_psx.json'
RECIPE = 'data/ff8_module_recipe.json'
WIDE = {'u8': 1, 'u16': 2, 'u24': 3, 'u32': 4}
#: tables of the kernel whose name in the module is another one: the kernel's `items` are the 33 that are used in battle
NAMED = {'battle_items': 'items'}
#: the seven parts that make one row of numbers, in that order (800227F4)
ABILITIES = 'junction_abilities', 'command_abilities', 'percent_abilities', 'character_abilities', 'party_abilities', 'gf_abilities', 'menu_abilities'
#: a character of a saved game (152 bytes) and a GF (68), field for field; `unread` is what no rule here reads [layout HIGH: docs/games/ff8-psx-junction.md; what is unread is kept as it is]
CHARACTER = (('hp', 'u16'), ('hp_added', 'u16'), ('experience', 'u32'), ('who', 'u8'), ('weapon', 'u8'), ('added', 'u8[6]'), ('spells', 'u8[64]'), ('commands', 'u8[4]'), ('abilities', 'u8[4]'), ('gfs', 'u16'), ('unread_90', 'u8[2]'),
             ('junctions', 'u8[20]'), ('fondness', 'u16[16]'), ('unread_144', 'u8[6]'), ('statuses', 'u16'))
GF = (('letters', 'u8[12]'), ('experience', 'u32'), ('unread_16', 'u8'), ('there', 'u8'), ('hp', 'u16'), ('known', 'u8[16]'), ('points', 'u8[21]'), ('unread_57', 'u8[7]'), ('learning', 'u8'), ('forgotten', 'u8[3]'))
RECORDS = {'starting_characters': (CHARACTER, 'The characters as a new game has them (`init.out`); 8 to 10, the three of the dream, are the first with their own weapon'), 'starting_gfs': (GF, 'The sixteen GFs as a new game has them; `with_party`: with the party where this module begins (by the recipe)')}
#: the bag (read by the provider `items`): the 199 items in one row of numbers, number 0 none, a hundred of one [HIGH: 80021034 stops there; the game has 198 places for the 198 there are]
BAG = (('items', 0, 199, 100),)
#: what the menus make and trade (tools/ff8_trade.py): their tables, from the menu programs
TRADE = {'refining': ({'list': 'u8', 'takes': 'u8', 'need': 'u8', 'makes': 'u8', 'gives': 'u16', 'level': 'u8'}, 'The 377 rows of refining, list after list: 0 item to magic, 1 item to item, 2 magic to magic, 3 medicine, 4 card to item (a card counts from 0); an ability of `kind` 6 names in `values` its list, its first and its last row there; `level`: what a GF that knows the ability must have'),
         'cards': ({'name': 'text', 'single': 'u8'}, 'The 110 cards by number; `single`: there is only one'),
         'shops': ({'name': 'text', 'goods': 'list:u8', 'marks': 'list:u8', 'dream': 'u8'}, 'The 20 shops: items, and with each its mark (0: only with the ability Familiar); `dream`: a shop of the dream'),
         'remodel': ({'gil': 'u32', 'items': 'list:u8', 'counts': 'list:u8'}, 'What a weapon is made of, by its row in `weapons`: those a junk shop makes, the first 28'),
         'magazines': ({'item': 'ref:items', 'weapons': 'list:u8'}, 'Which weapons a magazine shows; who has seen one there is offered it in a junk shop')}
#: places in `new_game.rest` that the rules read: the weapons whose making is known (80077E70) and the gil (80077E84)
DESIGNS_AT, GIL_AT = 24, 44
LAST_WITH_RECORD, DREAM = 8, (8, 9, 10)
#: and the pattern its windows are filled with, a picture in icons/ (docs/modules/format.md, `fill`)
LOOK = dict(T7.LOOK, fill='text')
READ_BY = {'characters': 'ff8-levels', 'magic': 'ff8-junction, ff8-stocks, ff8-use', 'gfs': 'ff8-gf', 'weapons': 'ff8-weapons', 'commands': 'ff8-junction', 'abilities': 'ff8-gf, ff8-junction, ff8-refine', 'items': 'items, ff8-use, ff8-shops', 'refining': 'ff8-refine', 'cards': 'ff8-refine', 'shops': 'ff8-shops', 'remodel': 'ff8-remodel', 'magazines': 'ff8-remodel', 'new_game': 'ff8-shops, ff8-remodel',
           'starting_characters': 'ff8-levels, ff8-weapons, ff8-junction, ff8-stocks, ff8-use', 'starting_gfs': 'ff8-gf'}


#: writing the files is the same for every module
write, write_icons, write_sounds = T7.write, T7.write_icons, T7.write_sounds


def data(name):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', name), encoding='utf-8') as f: return json.load(f)


def split_type(text):
    """('u8', 6 or None) of `u8[6]` and `u8`."""
    of, _x, many = text.partition('['); return of, int(many[:-1]) if many else None


def kind(text): of, many = split_type(text); of = 'u32' if of == 'u24' else of; return 'list:' + of if many else of
def layout(schema, name):
    """[(name, type, place, whether it is a text place)] of a record, and its size."""
    if name in RECORDS:
        out = []; at = 0
        for n, t in RECORDS[name][0]: of, many = split_type(t); out.append((n, t, at, False)); at += WIDE[of] * (many or 1)
        return out, at
    t = schema['tables'][NAMED.get(name, name)]; return [(f['name'], f['type'], f['at'], bool(f.get('text'))) for f in t['fields']], t['record']


def cut(b, fields):
    """{column: value} of a record; places of texts are left to whoever has the texts."""
    out = {}
    for n, t, at, text in fields:
        if text: continue
        of, many = split_type(t); w = WIDE[of]; v = [int.from_bytes(b[at + w * k:at + w * k + w], 'little') for k in range(many or 1)]; out[n] = v if many else v[0]
    return out


def kernel_tables(schema):
    """The kernel's tables that are tables of the module as they are: (name in the module, name in the schema)."""
    back = {v: k for k, v in NAMED.items()}; return [(back.get(n, n), n) for n in schema['tables'] if n not in ABILITIES and n != 'other_items']


def columns(schema, name):
    if name == 'abilities': return {'name': 'text', 'help': 'text', 'kind': 'u8', 'ap': 'u8', 'values': 'list:u8'}
    if name == 'items': return {'name': 'text', 'help': 'text', 'use': 'list:u8', 'price': 'u16', 'worth': 'u16'}
    out = {n: 'text' if text else kind(t) for n, t, _at, text in layout(schema, name)[0]}
    if name == 'magic': out['menu'] = 'list:u8'
    if name == 'starting_gfs': out = {'name': 'text', **out, 'with_party': 'u8'}
    return out


def names(schema): return [n for n, _s in kernel_tables(schema)] + ['abilities', 'items', *RECORDS, 'new_game', 'bag', 'starting_bag', 'look', 'menu_sounds', *TRADE, *module_ways.RECIPE_COLUMNS]


def plan(schema):
    lines = ['%s: %d tables' % (schema['edition'], len(names(schema)))]
    for name in names(schema):
        if name in module_ways.RECIPE_COLUMNS: cols = module_ways.RECIPE_COLUMNS[name]; label = {'maps': 'The places of the recipe and what each is called', 'exits': 'The ways between them, by the recipe; ' + module_ways.SAYS}[name]
        elif name in TRADE: cols, label = TRADE[name]
        elif name in ('new_game', 'bag', 'starting_bag', 'look', 'menu_sounds'): cols = {'new_game': {'rest': 'list:u8'}, 'look': LOOK}.get(name) or T7.NEUTRAL[name][0]; label = 'the rest of init.out' if name == 'new_game' else T7.NEUTRAL[name][1]
        else: cols = columns(schema, name); label = {'abilities': 'All abilities by the number a GF knows them by; `kind` 0 junction, 1 command, 2 percent, 3 character, 4 party, 5 GF, 6 menu', 'items': 'All items; `use`: what the menu does with one (kind, whom, two numbers)'}.get(name) or (RECORDS[name][1] if name in RECORDS else schema['tables'][NAMED.get(name, name)]['label'])
        lines.append('  %-20s %s%s\n      %s' % (name, label, ' (read by %s)' % READ_BY[name] if name in READ_BY else '', ', '.join('%s %s' % kv for kv in cols.items())))
    return '\n'.join(lines)


def _table(name, source, cols, rows): return {'table': name, 'source': source, 'columns': dict(cols), 'rows': rows}


def tables(disc, book=None):
    """{name: the table as the format writes it} from a disc (ff8_psx.Disc) and the recipe: names the disc leaves empty, who is with the party."""
    schema = data(SCHEMA); book = book or data(RECIPE); t = ff8_tables.Tables(disc, schema); menus = ff8_menu.Menus(disc); out = {}
    source = {'game': GAME, 'edition': edition(schema), 'from': 'the kernel, the menus\' tables and init.out of the owner\'s disc, by schemas/ff8_psx.json'}
    plain = lambda row: {n: list(v) if isinstance(v, (bytes, bytearray)) else v for n, v in row.items()}
    for name, of in kernel_tables(schema): out[name] = _table(name, source, columns(schema, name), [plain(r) for r in t.rows(of)])
    for i, r in enumerate(out['magic']['rows']): r['menu'] = list(menus.magic_uses()[i])
    for i, who in enumerate(book['characters']):
        if not out['characters']['rows'][i]['name']: out['characters']['rows'][i]['name'] = who['name']                       # the player names these two
    rows = []
    for k, part in enumerate(ABILITIES):
        s = schema['tables'][part]
        for i in range(s['count']): b = t.kernel.row(s['part'], s['record'], i); r = t.row(part, i); rows.append({'name': r['name'], 'help': r['help'], 'kind': k, 'ap': b[4], 'values': list(b[5:8])})
    out['abilities'] = _table('abilities', source, columns(schema, 'abilities'), rows)
    said = t.rows('items') + t.rows('other_items'); uses, prices = menus.uses(), menus.prices()
    out['items'] = _table('items', source, columns(schema, 'items'), [{'name': said[i]['name'], 'help': said[i]['help'], 'use': list(uses[i]), 'price': prices[i][0], 'worth': prices[i][1]} for i in range(199)])
    start = menus.start(); fields = layout(schema, 'starting_characters')[0]; people = [cut(b, fields) for b in start['characters']]
    for k, who in enumerate(DREAM): people.append(dict(people[0], who=who, weapon=start['rest'][40 + k]))
    out['starting_characters'] = _table('starting_characters', source, columns(schema, 'starting_characters'), people)
    here = [g['name'] for g in book['gfs']]; fields = layout(schema, 'starting_gfs')[0]; out['starting_gfs'] = _table('starting_gfs', source, columns(schema, 'starting_gfs'), [{'name': g['name'], **cut(g['record'], fields), 'with_party': int(g['name'] in here)} for g in start['gfs']])
    if sorted(here) != sorted(g['name'] for g in start['gfs'] if g['name'] in here): raise ValueError('the recipe names a GF the disc has not')
    out['new_game'] = _table('new_game', source, {'rest': 'list:u8'}, [{'rest': list(start['rest'])}])
    out.update(trade(menus, source)); out.update(bags(source)); out.update(module_ways.of_recipe(book, source)); return out


def trade(menus, source):
    """The tables of refining, of the cards, the shops and the junk shop."""
    names = menus.shop_names(); marks = menus.table('shop.bin', 640); shown = ff8_trade.magazines(menus)
    rows = {'refining': [{'list': k, 'takes': takes, 'need': need, 'makes': makes, 'gives': gives, 'level': level} for k in ff8_trade.KINDS for _text, gives, level, takes, need, makes in menus.refine(k)],
            'cards': [{'name': c[0], 'single': int(i >= ff8_trade.COMMON)} for i, c in enumerate(menus.cards())],
            'shops': [{'name': names[k], **{f: [marks[32 * k + 2 * i + at] for i in range(16) if marks[32 * k + 2 * i]] for f, at in (('goods', 0), ('marks', 1))}, 'dream': int(k in ff8_trade.DREAM_SHOPS)} for k in range(ff8_trade.SHOPS)],
            'remodel': [{'gil': gil, 'items': [i for i, _n in parts], 'counts': [n for _i, n in parts]} for gil, parts in menus.weapons()[:ff8_trade.MAKES]],
            'magazines': [{'item': i, 'weapons': w} for i, w in shown.items() if w]}
    return {name: _table(name, source, TRADE[name][0], r) for name, r in rows.items()}


def edition(schema): return schema['edition'].replace(GAME + ', ', '')


def bags(source, bag=BAG, held=()):
    return {'bag': _table('bag', source, T7.NEUTRAL['bag'][0], [dict(zip(('table', 'first', 'many', 'most'), row)) for row in bag]),
            'starting_bag': _table('starting_bag', source, T7.NEUTRAL['starting_bag'][0], [dict(zip(('slot', 'number', 'count'), row)) for row in held])}


# -- back again: the kernel and the records the reference rules read ---------------------------------------------------
def raw(schema, name, t):
    """The records from a table of the module, byte for byte; places of texts, which the module keeps as the texts themselves, are written FFFFh (none)."""
    fields, size = layout(schema, name); out = bytearray(size * len(t['rows']))
    for i, row in enumerate(t['rows']):
        for n, form, at, text in fields:
            of, many = split_type(form); w = WIDE[of]
            for k, v in enumerate([0xFFFF] if text else row[n] if many else [row[n]]): out[size * i + at + w * k:size * i + at + w * k + w] = v.to_bytes(w, 'little')
    return bytes(out)


def kernel(made):
    """A `ff8_junction.Kernel` with the parts the rules read, from the tables of a module."""
    schema = data(SCHEMA); parts = {}
    for name, of in kernel_tables(schema):
        if name in made: parts[schema['tables'][of]['part']] = raw(schema, name, made[name])
    for k, part in enumerate(ABILITIES): parts[schema['tables'][part]['part']] = b''.join(struct.pack('<2HB', 0xFFFF, 0xFFFF, r['ap']) + bytes(r['values']) for r in made['abilities']['rows'] if r['kind'] == k)
    many = 56; at = 4 + 4 * many; places = []; body = b''
    for i in range(many): places.append(at + len(body)); body += parts.get(i, b'')
    return J.Kernel(struct.pack('<I%dI' % many, many, *places) + body)


def records(made, name):
    """The saved records of a table of beginnings."""
    fields, size = layout(None, name); b = raw(None, name, made[name]); return [b[at:at + size] for at in range(0, len(b), size)]


# -- the menus' look and sounds ----------------------------------------------------------------------------------------
def sheet(b):
    """(lists of 16 colours, dots wide, dots high, one byte a dot) of a TIM of 16 colours."""
    if struct.unpack_from('<2I', b) != (0x10, 8): raise ValueError('no TIM of 16 colours')
    n, _x, _y, w, h = struct.unpack_from('<I4H', b, 8); colours = struct.unpack_from('<%dH' % (w * h), b, 20); at = 8 + n; _n, _x, _y, w, h = struct.unpack_from('<I4H', b, at)
    return [colours[i:i + 16] for i in range(0, len(colours), 16)], 4 * w, h, bytes(v >> s & 15 for v in b[at + 12:at + 12 + 2 * w * h] for s in (0, 4))


def look(disc, book):
    """(the table `look`, {name: (wide, high, RGBA)}) as the recipe's part `look` says: frame, hand and ground from the sheet of icons (`root/130`), the inks from the lists of colours of the letters (`root/129`).
    Where the pieces lie, and that the ground begins at its eighth dot and comes again every 16 rows, was found by eye and by the list of the strips at 8005295C of the main program [MEDIUM]."""
    colours, wide, _high, dots = sheet(disc.read('root/130')); b = disc.read('root/129'); letters = sheet(b[struct.unpack_from('<I', b, 4)[0]:])[0]          # the widths of the letters come first
    def piece(x, y, w, h, c):
        out = bytearray()
        for j in range(y, y + h):
            for i in range(x, x + w): v = colours[c][dots[j * wide + i]]; out += bytes((*T7._rgb(v), 255)) if v else b'\0\0\0\0'
        return w, h, out
    f = book['frame']; n = f['corner']; side = 2 * n + 1; frame = bytearray(4 * side * side); x0, y0 = f['place']; far = f['side'] - n
    for y in range(side):
        for x in range(side): sx, sy = (v if v < n else n if v == n else far + v - n - 1 for v in (x, y)); frame[4 * (y * side + x):4 * (y * side + x) + 4] = piece(x0 + sx, y0 + sy, 1, 1, f['colours'])[2]
    g = book['ground']; strips = [piece(*p, g['colours']) for p in g['pieces']]; high = strips[0][1]; lines = [b''.join(bytes(s[2][4 * s[0] * y:4 * s[0] * (y + 1)]) for s in strips) for y in range(high)]
    lines = [line[4 * g['from']:] + line[:4 * g['from']] for line in lines]; ground = b''.join(lines); many = len(ground) // 4
    if any(ground[4 * i + 3] != 255 for i in range(many)): raise ValueError('the ground has holes')
    under = [sum(ground[4 * i + k] for i in range(many)) // many for k in range(3)]                        # where the ground is not drawn: its middle colour
    h = book['hand']; ink = lambda which: list(T7._rgb(letters[book[which]['colours']][book[which]['colour']]))
    row = {'name': book['name'], 'frame': f['icon'], 'corner': n, 'inset': f['inset'], 'corners': under * 4, 'hand': h['icon'], 'ink': ink('ink'), 'ink_heading': ink('ink_heading'), 'ink_dim': ink('ink_dim'), 'ink_shadow': ink('ink_shadow'), 'fill': g['icon']}
    source = {'game': GAME, 'edition': edition(data(SCHEMA)), 'from': 'the sheets of icons and letters (root/130, root/129) of the owner\'s disc, by data/ff8_module_recipe.json'}
    return _table('look', source, LOOK, [row]), {f['icon']: (side, side, bytes(frame)), h['icon']: piece(*h['piece'], h['colours']), g['icon']: (many // high, high, ground)}


def menu_sounds(disc, book):
    """(the table `menu_sounds`, {name: WAV bytes}): the sounds the menu programs ask for (tools/ff8_use.py, SOUNDS) [HIGH], each played by the game's own sound program (tools/ff8_sound.py, Driver) without the chip's echo."""
    source = {'game': GAME, 'edition': edition(data(SCHEMA)), 'from': 'root/27 to root/29 of the owner\'s disc, played by the game\'s own sound program'}; player = lambda n: ff8_sound.Driver(disc).effect(n)
    return T7._menu_sounds([(e, book[e]['sound']) for e in T7.EVENTS if e in book], source), {name: spu.wav(player(n)) for name, n in {book[e]['sound']: book[e]['number'] for e in T7.EVENTS if e in book}.items()}



def songs(disc, book, folder, log=print):
    """The table `songs` and the songs in FOLDER/music, as the recipe's `songs` name them, played by the game's own sound program (tools/module_songs_play.py). Song 3 goes round after eleven minutes and takes about two."""
    import module_songs_play
    return module_songs_play.of_recipe('ff8', disc, book, folder, {'game': GAME, 'edition': edition(data(SCHEMA))}, log)


# -- made up -----------------------------------------------------------------------------------------------------------
MADE_UP = {'characters': 11, 'magic': 24, 'gfs': 16, 'weapons': 33, 'commands': 39, 'command_attacks': 12}
MADE_UP_SOURCE = 'made up by tools/ff8_module_tables.py --made-up %d'


def made_up(seed=1):
    """Tables of the same names and columns with numbers of no game, those the providers read; shaped so that every rule has something to do."""
    schema = data(SCHEMA); r = random.Random(seed); pick = lambda *v: r.choice(v); source = {'game': 'example', 'edition': 'made up for this page', 'from': MADE_UP_SOURCE % seed}; out = {}
    number = lambda t, top=None: (lambda of, many: [r.randrange((1 << 8 * WIDE[of]) if top is None else top) for _k in range(many)] if many else r.randrange((1 << 8 * WIDE[of]) if top is None else top))(*split_type(t))
    order = [w for w in range(MADE_UP['characters']) for _k in range(3)]                                   # whose weapon each of the 33 is
    many = {0: 20, 1: 19, 2: 19, 3: 20, 4: 5, 5: 9, 6: 24}; bits = list(range(19)); r.shuffle(bits); abilities = []
    for kind_, n in many.items():
        for i in range(n):
            values = [0, 0, 0]
            if kind_ == 0: values = list((0 if i == 0 else 1 << bits[i - 1]).to_bytes(3, 'little'))
            elif kind_ == 1: values = [r.randrange(1, MADE_UP['commands']), 0, 0]
            elif kind_ == 2: values = [i % 9, pick(5, 15, 25, 35, 55), 0]
            elif kind_ == 3: values = list((1 << i).to_bytes(3, 'little'))
            elif kind_ == 5: values = [0, i % 2, pick(5, 15, 25)]
            else: values = [r.randrange(8), 0, 0]
            abilities.append({'name': 'Made-up ability %d' % len(abilities) if len(abilities) else '', 'help': 'Of no game.', 'kind': kind_, 'ap': r.randrange(1, 200), 'values': values})
    out['abilities'] = _table('abilities', source, columns(schema, 'abilities'), abilities)
    for name, n in MADE_UP.items():
        rows = []
        for i in range(n):
            row = {f: 'Made-up %s %d' % (name, i) if f == 'name' else 'Of no game.' if text else number(t) for f, t, _at, text in layout(schema, name)[0]}
            if name == 'characters': row.update({'experience_level': r.randrange(5, 200), 'experience_curve': r.randrange(0, 60), 'hp': [r.randrange(20, 80), r.randrange(20, 250), r.randrange(100, 250)], 'limit': r.randrange(1, MADE_UP['commands']),
                                                 **{v: [r.randrange(20, 80), r.randrange(1, 60), r.randrange(4, 30), r.randrange(60, 250)] for v in ('strength', 'vitality', 'magic', 'spirit')}, **{v: [0, r.randrange(4, 40), r.randrange(10, 40), r.randrange(20, 250)] for v in ('speed', 'luck')}})
            if name == 'weapons': row.update({'character': order[i], 'strength': r.randrange(0, 40), 'hit': r.randrange(80, 255)})
            if name == 'commands': row['attack'] = pick(0, 255, r.randrange(12))
            if name == 'gfs':
                mine = r.sample(range(1, 20), 9) + r.sample(range(20, 78), 7) + r.sample(range(78, 116), 5); r.shuffle(mine); steps = []
                for k in range(21): steps += [pick(0, 0, r.randrange(1, 101), 101 + r.randrange(21), 255), pick(255, 255, r.randrange(21)), mine[k] if k < 18 else pick(0, mine[k]), 0]
                row.update({'hp_level': r.randrange(10, 60), 'hp_curve': r.randrange(20, 250), 'hp_base': r.randrange(50, 250), 'experience_level': r.randrange(20, 80), 'experience_curve': r.randrange(0, 60), 'abilities': steps})
            if name == 'magic':
                nothing = lambda v: 0 if r.random() < .3 else v
                row.update({f: nothing(r.randrange(1, 100)) for f in row if f.startswith('gives_')}); row['gives_hp'] = nothing(r.randrange(1, 60))
                row.update({'attack_element': nothing(1 << r.randrange(8)), 'attack_element_share': r.randrange(1, 101), 'defence_elements': nothing(r.randrange(256)), 'defence_element_share': r.randrange(1, 201)})
                row['menu'] = [pick(0, 1), 0, 0, 0]
                if i % 4 == 1: row.update({'kind': pick(3, 3, 5, 6), 'power': r.randrange(5, 60), 'menu': [1, 0, 0, 0], 'statuses_short': pick(0, 0x10, 0x40, 0xFF)})
                if i == 0: row = {f: '' if isinstance(v, str) else [0] * len(v) if isinstance(v, list) else 0 for f, v in row.items()}
            rows.append(row)
        out[name] = _table(name, source, columns(schema, name), rows)
    kinds = [(10, 0, 0, 0), (0, 3, 4, 0), (0, 3, 20, 0x40), (0, 0xB, 8, 0), (1, 0x23, 0, 0), (2, 0x2B, 0, 0), (3, 5, 10, 0), (3, 0xD, 20, 0), (4, 0x25, 0, 0), (5, 0x25, 0, 0), (6, 0x37, 0, 0), (6, 0x2B, 0, 0), (16, 3, 3, 100), (16, 0x83, 7, 200), (16, 3, 255, 60),
             (17, 5, 0x2A, 0), (17, 5, 9, 0), (17, 5, 40, 0), (18, 5, 0, 0), (20, 3, 1, 2), (20, 3, 10, 1), (20, 3, 1, 0x60), (21, 3, 0, 0x10), (12, 0, 0, 0), (9, 1, 0, 0)]
    out['items'] = _table('items', source, columns(schema, 'items'), [{'name': 'Made-up item %d' % i if i else '', 'help': 'Of no game.', 'use': list(k), 'price': r.randrange(1000), 'worth': r.randrange(256)} for i, k in enumerate(kinds)])
    gfs = []
    for i in range(16):
        row = {f: number(t) for f, t, _at, _x in layout(None, 'starting_gfs')[0]}; row.update({'name': 'Made-up GF %d' % i, 'letters': [0] * 12, 'there': 0, 'experience': r.randrange(1, 30000), 'hp': 9999, 'known': [0] * 16, 'points': [0] * 21, 'learning': 0, 'forgotten': [0] * 3, 'with_party': int(i < 5)})
        for k in r.sample(range(18), 5): a = out['gfs']['rows'][i]['abilities'][4 * k + 2]; row['known'][a >> 3] |= 1 << (a & 7);
        gfs.append({'name': row.pop('name'), **row})
    out['starting_gfs'] = _table('starting_gfs', source, columns(schema, 'starting_gfs'), gfs); people = []
    for i in range(MADE_UP['characters']):
        held = r.sample(range(1, MADE_UP['magic']), 6)
        people.append({'hp': r.randrange(50, 9999), 'hp_added': r.randrange(0, 200), 'experience': r.randrange(0, 40000), 'who': i, 'weapon': 3 * i, 'added': [r.randrange(4) for _k in range(6)], 'spells': [v for s in held for v in (s, r.randrange(1, 101))] + [0] * 52, 'commands': [0] * 4,
                       'abilities': [0] * 4, 'gfs': 0, 'unread_90': [0, 0], 'junctions': [0] * 20, 'fondness': [r.randrange(1000, 6001) for _k in range(16)], 'unread_144': [0] * 6, 'statuses': pick(0, 0, 0x10)})
    out['starting_characters'] = _table('starting_characters', source, columns(schema, 'starting_characters'), people)
    many = len(kinds); thing = lambda: r.randrange(1, many); rows = []; spell = lambda: r.randrange(1, MADE_UP['magic']); cards = 12
    for k, (a, b) in ff8_trade.KINDS.items():
        first = len(rows); per = 6; owners = [x for x in abilities if x['kind'] == 6][5 + 3 * k:8 + 3 * k + (k == 4)]              # three abilities a list, the last one more
        for j, x in enumerate(owners):
            x['values'] = [k, per * j, per * j + per - 1]
            for takes in r.sample(range(cards) if a == 'card' else range(1, MADE_UP['magic'] if a == 'magic' else many), per): rows.append({'list': k, 'takes': takes, 'need': pick(1, 1, 2, 5, 10), 'makes': next(x for x in iter(spell if b == 'magic' else thing, 0) if a != b or x != takes), 'gives': pick(1, 5, 20, 30, 100), 'level': pick(1, 1, 1, 60)})
    menu = [x for x in abilities if x['kind'] == 6]
    for x, v in zip(menu, (255, 255, 255, 128, 129)): x['values'] = [v, 0, 0]
    for x in menu[21:]: x['values'] = [255, 0, 0]
    made = {'refining': rows, 'cards': [{'name': 'Made-up card %d' % i, 'single': int(i >= 8)} for i in range(cards)],
            'shops': [{'name': 'Made-up shop %d' % i, 'goods': (g := r.sample(range(1, many), 5)), 'marks': [pick(255, 255, 0) for _x in g], 'dream': int(i == 3)} for i in range(4)],
            'remodel': [{'gil': 100 * r.randrange(1, 20), 'items': (g := r.sample(range(1, many), pick(1, 2, 4))), 'counts': [r.randrange(1, 9) for _x in g]} for _i in range(18)],
            'magazines': [{'item': many - 1, 'weapons': [1, 4, 7]}]}
    out.update({name: _table(name, source, TRADE[name][0], x) for name, x in made.items()}); rest = [0] * 108; rest[DESIGNS_AT:DESIGNS_AT + 4] = (0b001001001001001001).to_bytes(4, 'little'); rest[GIL_AT:GIL_AT + 4] = (3000).to_bytes(4, 'little')
    out['new_game'] = _table('new_game', source, {'rest': 'list:u8'}, [{'rest': rest}])
    out.update(bags(source, (('items', 0, len(kinds), 100),), ((0, 1, 9), (1, 4, 2), (3, 12, 1), (4, 10, 3)))); out['look'], out['menu_sounds'] = made_up_look()[0], made_up_sounds()[0]; return out


def made_up_look():
    """The look of no game of the module of VII with a ground: dots in a net."""
    table, pictures = T7.made_up_look(); table['rows'][0].update(name='Example look with a ground', fill='ground'); table['columns'] = dict(LOOK); table['source'] = dict(table['source'], **{'from': MADE_UP_SOURCE % 1})
    net = b''.join(bytes((60, 100, 70, 255) if (x + 2 * y) % 8 == 0 else (30, 70, 40, 255)) for y in range(8) for x in range(16)); return table, dict(pictures, ground=(16, 8, net))


def made_up_sounds(): table, sounds = T7.made_up_sounds(); return dict(table, source=dict(table['source'], **{'from': MADE_UP_SOURCE % 1})), sounds


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0]); p.add_argument('disc', nargs='?', help='a disc image of Final Fantasy VIII (USA, disc 1)')
    p.add_argument('--plan', action='store_true', help='print the tables and their columns'); p.add_argument('--out', help='the folder of the module: tables/, icons/ and sounds/ are written there'); p.add_argument('--made-up', type=int, metavar='SEED', help='numbers of no game instead of a disc')
    a = p.parse_args()
    if a.plan: print(plan(data(SCHEMA))); return 0
    if (not a.disc and a.made_up is None) or not a.out: p.error('a disc (or --made-up SEED) and --out are needed, or --plan')
    if a.made_up is not None: made = made_up(a.made_up); pictures, sounds = made_up_look()[1], made_up_sounds()[1]
    else:
        disc, book = X.Disc(a.disc), data(RECIPE); made = tables(disc, book); made['look'], pictures = look(disc, book['look']); made['menu_sounds'], sounds = menu_sounds(disc, book['menu_sounds'])
    listed = write(a.out, made); write_icons(a.out, pictures); write_sounds(a.out, sounds)
    for name, t in made.items(): print('%-20s %3d rows, %2d columns -> %s' % (name, len(t['rows']), len(t['columns']), listed[name]))
    print('for module.json: "sources": %s' % json.dumps({k: made['items']['source'][k] for k in ('game', 'edition')})); return 0


if __name__ == '__main__':
    sys.exit(main())
