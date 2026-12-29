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
attack, 255 in all 128 records of the disc [HIGH: read]; `raw` writes it back as that. Three tables are there for Materia alone: the
places of the magic menu, and from the main program the bits of the elements and the six orders of that menu.
Evidence: docs/games/ff7-psx.md, docs/games/ff7-psx-rules.md. Read-only on the disc.
"""
import argparse, json, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F, ff7_sound, spu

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
    'magic_order': ('magic_order', None, None, None),          # 56 places; the last two are empty, the routine reads 54
    'element_bits': ('element_bits', None, None, None),
    'magic_menu_orders': ('magic_menu_orders', None, None, None),
    'starting_characters': (None, 9, None, None),               # each of the nine as they join
    'new_game_characters': (None, 9, None, None),               # and the nine places of a new game
    'new_game': (None, 1, None, None),                          # what stands behind them: party, bag, Materia in stock, gil, clocks
}
#: tables whose rows are a character's record of a saved game (the schema's save.character), what they are, and where a disc has them.
#: The menu of names holds the nine as they join (docs/games/ff7-psx-shows.md: 801D02C8 copies a record from MENU/NAMEMENU.MNU at 904Ch
#: when somebody is named) [HIGH]; the kernel's fourth part begins with the nine places of a new game, equal to those but for the
#: places of Cait Sith and Vincent, where young Cloud and Sephiroth stand (`who` 9 and 10) [HIGH: compared on the disc, tools/verify.py].
RECORDS = {'starting_characters': ('The nine characters as they join: the records of the menu of names', lambda g: g.read('MENU/NAMEMENU.MNU')[0x904C:]),
           'new_game_characters': ('The nine places of a new game: `who` says whose record a place holds', lambda g: bytes(g.kernel[3]))}
#: The rest of the kernel's fourth part, behind the nine records: the fields of a saved game from `party` to the clocks (the schema's
#: save, places 1272 to 2960), and two stretches the schema gives no field, kept as they are [HIGH: the part is 2,876 bytes, a saved
#: game's bytes 84 to 2960; what the two stretches are for is not known].
REST = 1272, 2960, ({'at': 1275, 'name': 'unread_1275', 'type': 'u8'}, {'at': 2908, 'name': 'unread_2908', 'type': 'u8*32'})
#: The bag, as a table any game can bring (read by the provider `items`): which tables' rows lie in it, from which number on, how many
#: numbers, and how many of one the bag holds. VII counts items, weapons, armour and accessories in one row of numbers
#: (docs/games/ff7-psx.md) [HIGH]; a number of the bag is 9 bits, how many 7 bits, FFFFh nothing (the schema's save.items) [HIGH];
#: 99 of one is where the routine that adds to the bag stops (80025380) [HIGH].
BAG = ('items', 0, 128, 99), ('weapons', 128, 128, 99), ('armour', 256, 32, 99), ('accessories', 288, 32, 99)
NEUTRAL = {'menu_sounds': ({'event': 'text', 'sound': 'text'}, 'The sounds of the menu: what happens, and which file of sounds/ is heard', 'the provider of the slot look'),
           'look': (None, 'A game\'s own look of the menus: the window\'s colours, its frame and the hand in icons/, the inks', 'the provider of the slot look'), 'bag': ({'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, 'Which tables lie in the bag, and under which numbers', 'items'),
           'starting_bag': ({'slot': 'u16', 'number': 'u16', 'count': 'u8'}, 'What the bag of a new game holds, place for place (from new_game.items)', 'items')}


#: A game's own look of the menus, as a table any game can bring (read by the provider of the slot `look`): one row. The window is
#: filled from four colours at its corners and framed by the picture `frame` in icons/: a square of `corner`, 1 and `corner` dots, whose
#: corners are drawn as they are and whose middle lines are drawn along the edges; the filling begins `inset` dots inside. `hand` is the
#: picture that points at the chosen line. The inks are for plain words, headings, words that are less important, and the shadow
#: under every letter (`ink_shadow` is empty when the look has none).
LOOK = {'name': 'text', 'frame': 'text', 'corner': 'u8', 'inset': 'u8', 'corners': 'list:u8', 'hand': 'text', 'ink': 'list:u8', 'ink_heading': 'list:u8', 'ink_dim': 'list:u8',
        'ink_shadow': 'list:u8'}


def png(wide, high, rgba):
    """A picture as the bytes of a PNG file."""
    import zlib
    part = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = b''.join(b'\0' + bytes(rgba[4 * wide * y:4 * wide * (y + 1)]) for y in range(high))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', wide, high, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(rows, 9)) + part(b'IEND', b'')


def write_icons(folder, pictures):
    """icons/NAME.png for each picture (wide, high, RGBA)."""
    os.makedirs(os.path.join(folder, 'icons'), exist_ok=True)
    for name, (wide, high, rgba) in pictures.items():
        with open(os.path.join(folder, 'icons', name + '.png'), 'wb') as f: f.write(png(wide, high, rgba))


def window_sheets(g):
    """INIT/WINDOW.BIN: gzip parts, each behind six bytes that begin with its length (docs/games/ff7-psx-menus.md). The first is the sheet
    of the window, the marks and the digits, the second the letters; both are pictures with lists of 16 colours."""
    import zlib
    b = g.read('INIT/WINDOW.BIN'); p = 0; out = []
    while p + 6 < len(b) and int.from_bytes(b[p:p + 2], 'little'): n = int.from_bytes(b[p:p + 2], 'little'); out.append(zlib.decompress(b[p + 6:p + 6 + n], 31)); p += 6 + n
    def sheet(t):
        at = 8; n = int.from_bytes(t[at:at + 4], 'little'); _x, _y, w, h = struct.unpack_from('<4H', t, at + 4); colours = struct.unpack_from('<%dH' % (w * h), t, at + 12)
        at += n; _x, _y, w, h = struct.unpack_from('<4H', t, at + 4); d = t[at + 12:at + 12 + 2 * w * h]
        return [colours[i:i + 16] for i in range(0, len(colours), 16)], 4 * w, h, bytes(v >> s & 15 for v in d for s in (0, 4))
    return [sheet(t) for t in out[:2]]


def _rgb(v): return tuple((v >> s & 31) * 255 // 31 for s in (0, 5, 10))    # 5 bits a colour, as the PlayStation holds them


def look(g, book):
    """(the table `look`, {name: (wide, high, RGBA)}) for VII from the owner's disc, as the recipe's part `look` says: the frame's pieces and
    the hand cut from the window's sheet (where they lie was found by eye [MEDIUM]; the frame's three lines are grey, light and dark,
    downwards and to the right on every side, with the sheet's first list of colours), the four colours of a window from the main program (80049208: the blue every new
    game shows; found by its values, the routine that reads them is not read [MEDIUM]; which corner each is, from play [MEDIUM]), and
    the inks from the lists of colours of the letters [HIGH: docs/games/ff7-psx-menus.md]."""
    (colours, wide, _high, dots), (inks, _w, _h, _d) = window_sheets(g)
    def cut(x, y, w, h, c):
        out = bytearray()
        for j in range(y, y + h):
            for i in range(x, x + w): v = dots[j * wide + i]; out += bytes((*_rgb(colours[c][v]), 255)) if v else b'\0\0\0\0'
        return w, h, out
    f = book['frame']; n = f['corner']; side = 2 * n + 1; frame = bytearray(4 * side * side)
    def lay(piece, x, y):
        w, h, rgba = cut(*f['pieces'][piece], f['colours'])
        for j in range(h): frame[4 * ((y + j) * side + x):4 * ((y + j) * side + x + w)] = rgba[4 * j * w:4 * (j + 1) * w]
    for piece, x, y in (('top_left', 0, 0), ('top', n, 0), ('top_right', n + 1, 0), ('left', 0, n), ('right', n + 1, n), ('bottom_left', 0, n + 1), ('bottom', n, n + 1), ('bottom_right', n + 1, n + 1)): lay(piece, x, y)
    h = book['hand']; at = int(book['corners']['address'], 16) - 0x80010000
    ink = lambda which: list(_rgb(inks[2 * book[which]['letters']][book[which]['colour']]))            # every second list of the letters' colours is empty
    row = {'name': book['name'], 'frame': f['icon'], 'corner': n, 'inset': f['inset'], 'corners': list(g.main[at:at + 12]), 'hand': h['icon'],
           'ink': ink('ink'), 'ink_heading': ink('ink_heading'), 'ink_dim': ink('ink_dim'), 'ink_shadow': ink('ink_shadow')}
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'INIT/WINDOW.BIN and the main program of the owner\'s disc, by data/ff7_module_recipe.json'}
    return {'table': 'look', 'source': source, 'columns': dict(LOOK), 'rows': [row]}, {f['icon']: (side, side, bytes(frame)), h['icon']: cut(*h['piece'], h['colours'])}


#: what a menu can say happened: the hand moved, something was chosen, it cannot be, a page back, something was used, something was worn
EVENTS = 'move', 'ok', 'refused', 'back', 'used', 'worn'


def _menu_sounds(rows, source): return {'table': 'menu_sounds', 'source': source, 'columns': dict(NEUTRAL['menu_sounds'][0]), 'rows': [{'event': e, 'sound': s} for e, s in rows]}


def menu_sounds(g, book):
    """(the table `menu_sounds`, {name: WAV bytes}) as the recipe's part `menu_sounds` says: the sounds the menu's programs ask for by number
    (tools/ff7_use.py --sounds) [HIGH], each played by the game's own sound program on the bench into the chip (tools/ff7_sound.py, Driver).
    The chip's echo is left out: `used` and `worn` ask for it, so they end drier than in the game."""
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'SOUND/EFFECT.ALL, INSTR.ALL and INSTR.DAT of the owner\'s disc, played by the game\'s own sound program'}
    return _menu_sounds([(e, book[e]['sound']) for e in EVENTS if e in book], source), {name: spu.wav(ff7_sound.Driver(g).effect(n)) for name, n in {book[e]['sound']: book[e]['number'] for e in EVENTS if e in book}.items()}


def made_up_sounds():
    """Sounds of no game: short square tones, so many beats and so many dots of a wave a beat."""
    def tone(*waves): return spu.wav([(v, v) for wide in waves for i in range(900) for v in [(1 if i // wide % 2 else -1) * (900 - i) * 4]], 22050)
    return _menu_sounds([('move', 'cursor'), ('ok', 'cursor'), ('refused', 'refused'), ('back', 'back'), ('used', 'used'), ('worn', 'used')],
                        {'game': 'example', 'edition': 'made up for this page', 'from': 'made up by tools/ff7_module_tables.py'}), {'cursor': tone(12), 'refused': tone(80, 80), 'back': tone(24), 'used': tone(20, 14, 9)}


def write_sounds(folder, sounds):
    """sounds/NAME.wav for each sound."""
    os.makedirs(os.path.join(folder, 'sounds'), exist_ok=True)
    for name, data in sounds.items():
        with open(os.path.join(folder, 'sounds', name + '.wav'), 'wb') as f: f.write(data)


def made_up_look():
    """A look of no game: a frame of two lines with cut corners, a pointer of three dots more a row, a window from green to violet."""
    n = 3; side = 2 * n + 1; frame = bytearray(4 * side * side)
    for y in range(side):
        for x in range(side):
            edge = min(x, y, side - 1 - x, side - 1 - y); far = (x in (0, side - 1)) + (y in (0, side - 1))
            if far == 2 or edge > 1: continue
            frame[4 * (y * side + x):4 * (y * side + x) + 4] = bytes((240, 240, 200, 255) if edge == 0 else (90, 80, 60, 255))
    hand = bytearray(4 * 8 * 7)
    for y in range(7):
        for x in range(8):
            if x <= 2 * (3 - abs(y - 3)) + 1: hand[4 * (y * 8 + x):4 * (y * 8 + x) + 4] = bytes((250, 220, 90, 255))
    row = {'name': 'Example look', 'frame': 'frame', 'corner': n, 'inset': 2, 'corners': [20, 90, 60, 40, 30, 110, 10, 40, 30, 50, 10, 70], 'hand': 'pointer',
           'ink': [240, 240, 220], 'ink_heading': [250, 200, 90], 'ink_dim': [150, 160, 150], 'ink_shadow': []}
    source = {'game': 'example', 'edition': 'made up for this page', 'from': 'made up by tools/ff7_module_tables.py'}
    return {'table': 'look', 'source': source, 'columns': dict(LOOK), 'rows': [row]}, {'frame': (side, side, bytes(frame)), 'pointer': (8, 7, bytes(hand))}


def bag_of(words):
    """Rows of `starting_bag` from the words of a saved game's bag."""
    return [{'slot': i, 'number': w & 511, 'count': w >> 9} for i, w in enumerate(words) if w != 0xFFFF]


def bag_words(rows, slots):
    """And the words back from the rows: what verify.py compares with the disc."""
    out = [0xFFFF] * slots
    for r in rows: out[r['slot']] = r['number'] | r['count'] << 9
    return out


def neutral(made, bag=BAG, source=None):
    """The tables no kernel has in that form, from those it has."""
    source = source or made['new_game']['source']
    return {'bag': {'table': 'bag', 'source': source, 'columns': NEUTRAL['bag'][0], 'rows': [dict(zip(('table', 'first', 'many', 'most'), row)) for row in bag]},
            'starting_bag': {'table': 'starting_bag', 'source': source, 'columns': NEUTRAL['starting_bag'][0], 'rows': bag_of(made['new_game']['rows'][0]['items'])}}


#: what reads them; the columns a provider needs are fixed with its code (roadmap M4, M5)
READ_BY = {'characters': 'ff7-levels, ff7-limits', 'curves': 'ff7-levels', 'growth_steps': 'ff7-levels', 'commands': 'ff7-battle', 'attacks': 'ff7-battle, ff7-materia',
           'items': 'items, ff7-use', 'weapons': 'ff7-equipment', 'armour': 'ff7-equipment', 'accessories': 'ff7-equipment', 'materia': 'ff7-materia', 'materia_effects': 'ff7-materia',
           'magic_order': 'ff7-materia', 'element_bits': 'ff7-materia', 'magic_menu_orders': 'ff7-materia', 'starting_characters': 'ff7-levels, ff7-equipment, ff7-materia, ff7-use', 'new_game_characters': 'the party of a new game, not built yet', 'new_game': 'ff7-materia (the stock); the rest waits'}


def kind(field):
    """A field of the schema as a column of the format: u8, i16, list:u8 ..."""
    of, _x, many = field['type'].partition('*')
    one = ('i' if of[0] == 's' else 'u') + of[1:]
    return 'list:' + one if many else one


def layout(schema, name):
    """(what the schema says of the table, its record, its fields). The characters of a new game are records of a saved game."""
    if name in RECORDS: return {'label': RECORDS[name][0], 'count': TABLES[name][1]}, schema['save']['character']['record'], schema['save']['character']['fields']
    if name == 'new_game':
        first, end, more = REST; fields = sorted([f for f in schema['save']['fields'] if first <= f['at'] < end] + list(more), key=lambda f: f['at'])
        return {'label': 'What a new game begins with behind its nine characters: party, bag, Materia in stock, gil, clocks', 'count': 1}, end - first, [dict(f, at=f['at'] - first) for f in fields]
    t = schema['tables'][TABLES[name][0]]; return t, t['record'], t['fields']


def columns(schema, name):
    of, _rows, names, helps = TABLES[name]
    out = {'name': 'text'} if names else {}
    if helps: out['help'] = 'text'
    out.update((f['name'], kind(f)) for f in layout(schema, name)[2])
    return out


def plan(schema):
    lines = ['%s, %s: %d tables of the kernel as tables of the module' % (GAME, schema['edition'], len(TABLES))]
    for name, (of, rows, _n, _h) in TABLES.items():
        t = layout(schema, name)[0]
        lines.append('  %-16s %3d rows  %s (read by %s)\n      %s' % (name, rows or t['count'], t['label'], READ_BY[name], ', '.join('%s %s' % kv for kv in columns(schema, name).items())))
    lines.append('and %d tables no kernel has in that form, written from those:' % len(NEUTRAL))
    for name, (cols, label, reader) in NEUTRAL.items(): lines.append('  %-16s %s (read by %s)\n      %s' % (name, label, reader, ', '.join('%s %s' % kv for kv in (cols or LOOK).items())))
    return '\n'.join(lines)


def tables(g):
    """{name: the table as the format writes it} from a disc (ff7_psx.Game)."""
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'INIT/KERNEL.BIN, the main program and the menu of names of the owner\'s disc, by schemas/ff7_psx.json'}
    out = {}
    for name, (of, rows, names, helps) in TABLES.items():
        count = rows or g.schema['tables'][of]['count']; held = RECORDS[name][1](g) if name in RECORDS else bytes(g.kernel[3])[132 * 9:] if name == 'new_game' else None
        named = g.names(names) if names else None
        told = g.texts(helps) if helps else None
        made = []
        for i in range(count):
            row = {}
            if named is not None: row['name'] = named[i] if i < len(named) else ''
            if told is not None: row['help'] = told[i] if i < len(told) else ''
            if held is not None: _t, size, fields = layout(g.schema, name); row.update(g.split(held[size * i:size * i + size], fields))
            else: row.update(g.fields(of, i))
            made.append(row)
        out[name] = {'table': name, 'source': source, 'columns': columns(g.schema, name), 'rows': made}
    out.update(neutral(out))
    return out


#: bytes of a record that the schema gives no field, and what stands there in every record of the disc
GAPS = {'attacks': {3: 255}}


def raw(schema, name, t):
    """The kernel's table from a table of the module, byte for byte: every field back at its place (names and help lines are no part of it)."""
    _s, size, fields = layout(schema, name); out = bytearray(size * len(t['rows']))
    for i, row in enumerate(t['rows']):
        for at, value in GAPS.get(name, {}).items(): out[size * i + at] = value
        for f in fields:
            of, _x, many = f['type'].partition('*'); wide = int(of[1:]) // 8; v = row[f['name']]
            for k, x in enumerate(v if many else [v]): out[size * i + f['at'] + wide * k:size * i + f['at'] + wide * (k + 1)] = x.to_bytes(wide, 'little', signed=of[0] == 's')
    return bytes(out)


#: rows of the made-up tables: few, but number 25 of the accessories and the Materia the rules know by number must be there
MADE_UP = {'characters': 3, 'curves': 16, 'growth_steps': 3, 'commands': 32, 'attacks': 128, 'items': 16, 'weapons': 16, 'armour': 8, 'accessories': 32, 'materia': 96, 'materia_effects': 24,
           'magic_order': 56, 'element_bits': 32, 'magic_menu_orders': 6, 'starting_characters': 3, 'new_game_characters': 3, 'new_game': 1}
#: the made-up bag: the example's own table of items has three rows
MADE_UP_BAG = ('items', 0, 3, 99), ('weapons', 128, MADE_UP['weapons'], 99), ('armour', 256, MADE_UP['armour'], 9), ('accessories', 288, MADE_UP['accessories'], 99)
#: what the rules know a Materia by, whatever a table says: its number -> (kind, kind within it)
BY_NUMBER = {7: (1, 4), 10: (1, 4), 11: (0, 3), 13: (0, 2), 0x2C: (7, 5)}
#: the kinds a made-up Materia is drawn from, and what its six values may be: (kind, kind within it, first value, the others)
KINDS = [(0, 0, (0x62, 0x0C, 5), 'any'), (0, 2, range(12), 'levels'), (0, 3, (0,), 'any'), (0, 4, range(12), 'levels'), (1, 4, range(5), 'levels'), (1, 2, range(5), 'levels'), (2, 1, range(0x18, 0x1C), 'commands'),
         (3, 3, (0x15, 0x16, 0x17), 'any'), (4, 3, (0,), 'any'), (5, 2, (0x51, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5A, 0x5C, 0x5D, 0x5E, 0x5F, 0x63), 'levels'), (6, 1, (5, 6, 8, 9, 10, 11, 12, 0x14), 'second'),
         (7, 5, (0,), 'any'), (8, 0, (0,), 'any'), (9, 1, range(56), 'spells'), (10, 0, (0,), 'any'), (11, 3, range(0x38, 0x48), 'any'), (12, 0, (0,), 'any'), (15, 15, (255,), 'none')]
#: how often each of them is drawn: magic, summons and support Materia most, as in a game
OFTEN = [2, 4, 1, 2, 3, 1, 2, 3, 1, 14, 8, 0, 1, 20, 1, 8, 1, 3]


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
    def materia(i):
        """A Materia whose kind and values fit together, so that every part of the rule is met."""
        kind, within, first, rest = KINDS[r.choices(range(len(KINDS)), OFTEN)[0]]
        if i in BY_NUMBER: kind, within, first, rest = next(k for k in KINDS if k[:2] == BY_NUMBER[i])
        elif 20 <= i < 20 + len(KINDS): kind, within, first, rest = KINDS[i - 20]            # every kind is there at least once
        levels = 1 if rest == 'none' else r.randrange(1, 6); ap = sorted(r.randrange(1, 600) for _k in range(levels - 1)) + [0xFFFF] * (5 - levels)
        v = [r.choice(list(first))]
        if rest == 'levels': v += [r.randrange(1, 101) if k < levels else 255 for k in range(5)]
        elif rest == 'commands': v += [r.randrange(0x18, 0x1C) if k < levels else 255 for k in range(5)]
        elif rest == 'second': v += [pick(7, 0x11, 255, 255)] + [255] * 4
        elif rest == 'spells': v = [r.randrange(56) if k < levels and r.random() < .85 else 255 for k in range(6)]
        elif rest == 'none': v = [255] * 6
        else: v += [r.randrange(256) for _k in range(5)]
        return {'ap': ap[:4], 'equip_effect': pick(255, r.randrange(23)), 'statuses': [r.randrange(256) for _k in range(3)], 'element': pick(255, r.randrange(16)), 'kind': within << 4 | kind, 'values': v}
    out = {}
    for name, (of, _rows, names, helps) in TABLES.items():
        made = []
        for i in range(MADE_UP[name]):
            row = {}
            if names: row['name'] = 'Made-up %s %d' % (name, i)
            if helps: row['help'] = 'Of no game.'
            row.update((f['name'], one(name, f, i)) for f in layout(schema, name)[2])
            if name == 'materia': row.update(materia(i))
            elif name in RECORDS:                                # somebody a rule can take: what is worn is there, a few Materia, HP and MP not above their most
                stone = lambda: 0xFFFFFFFF if r.random() < .6 else r.randrange(MADE_UP['materia']) | r.choice([0, 0xFFFFFF, r.randrange(60000)]) << 8
                hp, mp = r.randrange(100, 2000), r.randrange(10, 300)
                row.update({'who': i, 'level': r.randrange(1, 30), 'weapon': r.randrange(MADE_UP['weapons']), 'armour': r.randrange(MADE_UP['armour']), 'accessory': pick(255, r.randrange(MADE_UP['accessories'])),
                            'sources': [r.randrange(8) for _k in range(6)], 'hp': r.randrange(1, hp + 1), 'hp_own': hp, 'hp_max': hp, 'mp': r.randrange(0, mp + 1), 'mp_own': mp, 'mp_max': mp,
                            'experience': r.randrange(50000), 'weapon_materia': [stone() for _k in range(8)], 'armour_materia': [stone() for _k in range(8)]})
            elif name == 'new_game':                             # two in the party, a few things in the bag (one place left empty between), three Materia in stock
                things = [(0, 3), (129, 1), None, (258, 9), (300, 2)]
                row.update({'party': [0, 1, 255], 'unread_1275': 255, 'items': [0xFFFF if x is None else x[0] | x[1] << 9 for x in things] + [0xFFFF] * (len(row['items']) - len(things)),
                            'materia': [5, 14 | 700 << 8, 73 | 0xFFFFFF << 8] + [0xFFFFFFFF] * (len(row['materia']) - 3), 'stolen_materia': [0xFFFFFFFF] * len(row['stolen_materia']),
                            'unread_2908': [255] * 32, 'gil': 1234, 'seconds': 0, 'clock': 0, 'seconds_part': 0, 'clock_part': 0})
            elif name == 'magic_order': row['place'] = 255 if i >= 54 else (i % 4) << 5 | i // 4 if i < 48 else (i - 48) % 4 << 5 | 12 + (i - 48) // 4
            elif name == 'magic_menu_orders': row['rows'] = [[0, 1, 2, 3], [0, 2, 1, 3], [2, 0, 1, 3], [1, 0, 2, 3], [3, 2, 1, 0], [2, 3, 0, 1]][i]
            elif name == 'element_bits': row['bits'] = 1 << (i * 7 % 16)
            made.append(row)
        out[name] = {'table': name, 'source': source, 'columns': columns(schema, name), 'rows': made}
    for name in RECORDS:                                         # whoever stands there can wear what they wear
        for row in out[name]['rows']:
            for column, table in (('weapon', 'weapons'), ('armour', 'armour'), ('accessory', 'accessories')):
                if row[column] != 255 and row['who'] < 16: out[table]['rows'][row[column]]['characters'] |= 1 << row['who']
    out.update(neutral(out, MADE_UP_BAG)); out['look'] = made_up_look()[0]; out['menu_sounds'] = made_up_sounds()[0]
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
