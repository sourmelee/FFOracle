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
places of the magic menu, and from the main program the bits of the elements and the six orders of that menu. What lies outside the
kernel stands in tables of its own (MORE): the limit breaks and the shops from the menu's programs, monsters, their attacks and scripts
and the battles from BATTLE/SCENE.BIN. A scene repeats a monster and an attack wherever they are used; every copy is the same, a script
too once the bytes behind its end are left off [HIGH: compared, 352 monsters, 760 attacks, 341 monsters with scripts], so one table holds each once.
Evidence: docs/games/ff7-psx.md, docs/games/ff7-psx-rules.md. Read-only on the disc.
"""
import argparse, json, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_ai, ff7_battle_made_up, ff7_encounters, ff7_field, ff7_menus, module_fights, module_people, module_scenes, module_ways, ff7_psx as F, ff7_sound, spu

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
    'random_table': ('random_table', None, None, None),        # the 256 numbers every throw of the game is one of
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


#: the sounds scenes ask for
EFFECTS = {'file': 'text', 'name': 'text', 'number': 'u16'}


def _menu_sounds(rows, source): return {'table': 'menu_sounds', 'source': source, 'columns': dict(NEUTRAL['menu_sounds'][0]), 'rows': [{'event': e, 'sound': s} for e, s in rows]}


def menu_sounds(g, book):
    """(the table `menu_sounds`, {name: WAV bytes}) as the recipe's part `menu_sounds` says: the sounds the menu's programs ask for by number
    (tools/ff7_use.py --sounds) [HIGH], each played by the game's own sound program on the bench into the chip (tools/ff7_sound.py, Driver).
    The chip's echo is left out: `used` and `worn` ask for it, so they end drier than in the game."""
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'SOUND/EFFECT.ALL, INSTR.ALL and INSTR.DAT of the owner\'s disc, played by the game\'s own sound program'}
    return _menu_sounds([(e, book[e]['sound']) for e in EVENTS if e in book], source), {name: spu.wav(ff7_sound.Driver(g).effect(n)) for name, n in {book[e]['sound']: book[e]['number'] for e in EVENTS if e in book}.items()}



def effects(g, book):
    """(the table `effects`, {name: WAV bytes}) of the sounds the recipe's scenes ask for: `effects` with the name of the file, what it is, its number in SOUND/EFFECT.ALL and how long it is played at most (one that never ends is cut there and begins again)."""
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'SOUND/EFFECT.ALL, INSTR.ALL and INSTR.DAT of the owner\'s disc, played by the game\'s own sound program; the numbers: the scripts of its fields'}
    return {'table': 'effects', 'source': source, 'columns': dict(EFFECTS), 'rows': [{'file': e['name'], 'name': e['title'], 'number': e['number']} for e in book['effects']]}, {e['name']: spu.wav(ff7_sound.Driver(g).effect(e['number'], e.get('seconds', 6.0))) for e in book['effects']}


def songs(g, book, folder, log=print):
    """The table `songs` and the songs in FOLDER/music, as the recipe's `songs` name them, played by the game's own sound program (tools/module_songs_play.py)."""
    import module_songs_play
    return module_songs_play.of_recipe('ff7', g, book, folder, {'game': GAME, 'edition': g.schema['edition']}, log)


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


# -- what lies outside the kernel ------------------------------------------------------------------------------
def _fields(schema, table): return {f['name']: kind(f) for f in schema['tables'][table]['fields']}


def _scene(schema, part): return {f['name']: kind(f) for f in schema['scene'][part]['fields']}


#: the parts of a place of a battle, each a list with one entry for each monster that stands there
PLACES = {'monsters': 'list:u16', 'x': 'list:i16', 'y': 'list:i16', 'z': 'list:i16', 'rows': 'list:u16', 'cover': 'list:u16', 'place_flags': 'list:u32'}
SCRIPT = {'event': 'u8', 'code': 'list:u8'}
#: table -> (its columns from the schema, what it is, who reads it)
MORE = {
    'limits': (lambda s: {'name': 'text', 'help': 'text', **_fields(s, 'attacks')}, 'The limit breaks: records like the attacks (LIMTMENU.MNU); `characters.limits` names them, 128 up', 'ff7-battle; ff7-limits names them'),
    'shops': (lambda s: {'name': 'text', 'place': 'text', 'kind': 'u8', 'stones': 'list:u8', 'goods': 'list:u16'},
              'The shops (SHOPMENU.MNU): what each sells, a number of the bag or, where `stones` says 1, a Materia; `place` is the place whose script opens it, empty when none does', 'ff7-shops'),
    'prices': (lambda s: {'price': 'u32'}, 'What a thing costs, row for row by its number in the bag (SHOPMENU.MNU)', 'ff7-shops'),
    'materia_prices': (lambda s: {'price': 'u32'}, 'What a Materia costs (SHOPMENU.MNU)', 'ff7-shops'),
    'monsters': (lambda s: {'name': 'text', **_scene(s, 'monsters')}, 'The monsters, by number; a number no battle uses has no name', 'ff7-battle'),
    'monster_attacks': (lambda s: {'number': 'u16', 'name': 'text', **_fields(s, 'attacks')}, 'The attacks of monsters that the kernel has not got (numbers from 256 on)', 'ff7-battle'),
    'monster_scripts': (lambda s: {'monster': 'u16', **SCRIPT}, 'What a monster does: a script for each event that has one (tools/ff7_ai.py), up to its end', 'ff7-ai'),
    'battles': (lambda s: {**{n: k for n, k in _scene(s, 'setups').items() if n != 'unread_6'}, **PLACES}, 'The 1,024 battles: their setup, and the monsters with their places', 'ff7-battle'),
    'battle_scripts': (lambda s: {'battle': 'u16', **SCRIPT}, 'Scripts of a battle itself', 'ff7-ai'),
    'field_random_table': (lambda s: {'number': 'u8'}, 'The 256 numbers of the field, each once: what decides whether a battle comes (FIELD.BIN 800E0638)', 'ff7-encounters'),
    'character_scripts': (lambda s: {'character': 'u8', **SCRIPT}, 'Scripts of the characters and of what they carry (kernel, part 2, from 61Ch)', 'ff7-ai'),
}
FIRST_OWN = 256                                                                # attacks below are the kernel's, also where a scene repeats them


def _code(raw):
    """A script up to its last end: what stands behind it belongs to nobody."""
    at, _command, rest = ff7_ai.steps(raw)[-1]; return list(raw[:at + 1 + len(rest)])


def _fields_of(g): fields = ff7_field.Game.__new__(ff7_field.Game); fields.__dict__ = g.__dict__; return fields      # the same disc, as the reader of the fields has it


def more(g):
    """{name: rows} of the tables of MORE from a disc."""
    out = {n: [] for n in MORE}; names, help = g.names('attacks'), g.texts('magic_help')
    out['limits'] = [{'name': names[128 + i].strip(), 'help': help[128 + i], **g.limit(i)} for i in range(128)]
    fields = _fields_of(g); out['field_random_table'] = [{'number': n} for n in ff7_encounters.dice_of(g)]; menus = ff7_menus.Menus(fields); kinds = menus.shop_kinds()
    try: opened = menus.openers()
    except FileNotFoundError: opened = {}                                      # a folder of files without the list of their places on the disc: the shops stay without a place's name
    for i in range(ff7_menus.SHOP_COUNT):
        k, goods = menus.shop(i); out['shops'].append({'name': kinds[k], 'place': next(iter(opened.get(i, {'': ''}).values())), 'kind': k, 'stones': [int(stone) for stone, _n in goods], 'goods': [n for _stone, n in goods]})
    out['prices'] = [{'price': menus.price(False, i)} for i in range(320)]; out['materia_prices'] = [{'price': menus.price(True, i)} for i in range(96)]
    parts = [f['name'] for f in g.schema['scene']['monsters']['fields']]; found = {}; attacks = {}
    for s in range(len(g.scenes)):
        for n, (name, record) in g.attacks_of(s).items():
            if n >= FIRST_OWN: attacks[n] = {'number': n, 'name': name, **record}
        for m, scripts in zip(g.part(s, 'enemies')['monsters'], g.monster_scripts(s)):
            if m != 0xFFFF and scripts and m not in found: found[m] = [{'monster': m, 'event': e, 'code': _code(raw)} for e, (_at, raw) in sorted(scripts.items())]
        for k, scripts in enumerate(g.battle_scripts(s)):
            for e, (_at, raw) in sorted((scripts or {}).items()): out['battle_scripts'].append({'battle': 4 * s + k, 'event': e, 'code': _code(raw)})
    everybody = [g.monster(i) for i in range(g.MONSTERS)]; empty = {f['name']: [0] * int(f['type'].partition('*')[2]) if '*' in f['type'] else 0 for f in g.schema['scene']['monsters']['fields']}
    while not everybody[-1]: everybody.pop()
    out['monsters'] = [{'name': m['name'], **{p: m[p] for p in parts}} if m else {'name': '', **empty} for m in everybody]
    out['monster_attacks'] = [attacks[n] for n in sorted(attacks)]; out['monster_scripts'] = [row for m in sorted(found) for row in found[m]]
    for i in range(g.BATTLES):
        b = g.battle(i); there = b['places']
        out['battles'].append({**{n: v for n, v in b['setup'].items() if n != 'unread_6'}, 'monsters': [p['monster'] for p in there], **{c: [p['position'][a] for p in there] for a, c in enumerate('xyz')},
                               'rows': [p['row'] for p in there], 'cover': [p['cover'] for p in there], 'place_flags': [p['flags'] for p in there]})
    out['character_scripts'] = [{'character': who, 'event': e, 'code': _code(raw)} for who, scripts in enumerate(g.character_scripts()) for e, (_at, raw) in sorted((scripts or {}).items())]
    return out


#: what reads them; the columns a provider needs are fixed with its code (roadmap M4, M5)
READ_BY = {'characters': 'ff7-levels, ff7-limits', 'curves': 'ff7-levels', 'growth_steps': 'ff7-levels', 'commands': 'ff7-battle', 'attacks': 'ff7-battle, ff7-materia',
           'items': 'items, ff7-use', 'weapons': 'ff7-equipment', 'armour': 'ff7-equipment', 'accessories': 'ff7-equipment', 'materia': 'ff7-materia', 'materia_effects': 'ff7-materia',
           'magic_order': 'ff7-materia', 'element_bits': 'ff7-materia', 'magic_menu_orders': 'ff7-materia', 'random_table': 'ff7-battle', 'starting_characters': 'ff7-levels, ff7-equipment, ff7-materia, ff7-use', 'new_game_characters': 'the party of a new game, not built yet', 'new_game': 'ff7-materia (the stock), ff7-shops (gil); the rest waits'}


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
    lines.append('%d tables from outside the kernel:' % len(MORE))
    for name, (cols, label, reader) in MORE.items(): lines.append('  %-16s %s (read by %s)\n      %s' % (name, label, reader, ', '.join('%s %s' % kv for kv in cols(schema).items())))
    lines.append('  %-16s %s (read by %s)\n      %s' % ('encounters', 'The battles on the way, for the maps of the recipe', 'ff7-encounters', ', '.join('%s %s' % kv for kv in ff7_encounters.COLUMNS.items())))
    lines.append('and %d tables no kernel has in that form, written from those:' % len(NEUTRAL))
    for name, (cols, label, reader) in NEUTRAL.items(): lines.append('  %-16s %s (read by %s)\n      %s' % (name, label, reader, ', '.join('%s %s' % kv for kv in (cols or LOOK).items())))
    return '\n'.join(lines)


def tables(g, book=None):
    """{name: the table as the format writes it} from a disc (ff7_psx.Game). `book`: the recipe, whose maps say which fields they stand for; without it there are no maps and no battles on the way."""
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
    out.update(neutral(out)); outside = dict(source, **{'from': 'the programs of the menu and BATTLE/SCENE.BIN of the owner\'s disc, by schemas/ff7_psx.json'})
    out.update((n, {'table': n, 'source': outside, 'columns': MORE[n][0](g.schema), 'rows': rows}) for n, rows in more(g).items())
    if book and book.get('maps'):
        out.update(module_ways.of_recipe(book, book['module']['sources'][0]))
        out['encounters'] = {'table': 'encounters', 'source': dict(source, **{'from': 'the fields of the owner\'s disc (tools/ff7_encounters.py); which part of a map stands for which field, by hand'}), 'columns': dict(ff7_encounters.COLUMNS), 'rows': ff7_encounters.rows_of(_fields_of(g), book)}
        if book.get('people'): out.update(dwellers(_fields_of(g), book, out))
    return out


def dwellers(g, book, made):
    """The tables `people`, `talk`, `chests` and `fights` of the recipe: what is said comes from the texts of the fields by number, what a chest holds is named there by its number in the bag or its Materia."""
    fields = {f.name: f for f in g.every_field}; talk = module_people.Talk(); stones = [r['name'] for r in made['materia']['rows']]; source = book['module']['sources'][0]
    def pages(field, numbers):
        """A text's first line is the speaker when the words behind it stand between quotation marks; a page of the game stays one; marks of colour go, and the game's own line breaks."""
        out = []
        for i in numbers:
            whole = fields[field].texts[i]; name, _, rest = whole.partition('\n'); speaks = rest.startswith('\u201c')
            for page in (rest if speaks else whole).split('\f'):
                plain = lambda t: ' '.join(re.sub(r'\{(\w[^}]*)\}', lambda m: m[1] if m[1] in F.CHARACTERS else '', t).split())
                out.append((plain(name) if speaks else '', plain(page).strip('\u201c\u201d')))
        return out
    said = lambda lines: pages(lines['field'], lines['texts'])
    holds = lambda c: {'mark': c['mark'], 'number': c.get('item', -1), 'count': c.get('count', 1), 'stone': stones.index(c['materia']) if c.get('materia') else -1}
    known = {'join': [c['name'] for c in book['characters']], 'part': [c['name'] for c in book['characters']], 'stone': stones, 'sound': [e['name'] for e in book.get('effects', [])]}
    out = {'fights': module_fights.of_recipe(book, source, said, talk), **module_scenes.of_recipe(book, source, said, talk, lambda does, name: known[does].index(name))}
    out.update(module_people.of_recipe(book, source, lambda p: pages(p['field'], p['says']), holds, talk)); return out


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
           'magic_order': 56, 'element_bits': 32, 'magic_menu_orders': 6, 'starting_characters': 3, 'new_game_characters': 3, 'new_game': 1, 'random_table': 256}
MADE_UP_BAG = ('items', 0, MADE_UP['items'], 99), ('weapons', 128, MADE_UP['weapons'], 99), ('armour', 256, MADE_UP['armour'], 9), ('accessories', 288, MADE_UP['accessories'], 99)
#: what the rules know a Materia by, whatever a table says: its number -> (kind, kind within it)
BY_NUMBER = {7: (1, 4), 10: (1, 4), 11: (0, 3), 13: (0, 2), 0x2C: (7, 5)}
#: the kinds a made-up Materia is drawn from, and what its six values may be: (kind, kind within it, first value, the others)
KINDS = [(0, 0, (0x62, 0x0C, 5), 'any'), (0, 2, range(12), 'levels'), (0, 3, (0,), 'any'), (0, 4, range(12), 'levels'), (1, 4, range(5), 'levels'), (1, 2, range(5), 'levels'), (2, 1, range(0x18, 0x1C), 'commands'),
         (3, 3, (0x15, 0x16, 0x17), 'any'), (4, 3, (0,), 'any'), (5, 2, (0x51, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5A, 0x5C, 0x5D, 0x5E, 0x5F, 0x63), 'levels'), (6, 1, (5, 6, 8, 9, 10, 11, 12, 0x14), 'second'),
         (7, 5, (0,), 'any'), (8, 0, (0,), 'any'), (9, 1, range(56), 'spells'), (10, 0, (0,), 'any'), (11, 3, range(0x38, 0x48), 'any'), (12, 0, (0,), 'any'), (15, 15, (255,), 'none')]
#: how often each of them is drawn: magic, summons and support Materia most, as in a game
OFTEN = [2, 4, 1, 2, 3, 1, 2, 3, 1, 14, 8, 0, 1, 20, 1, 8, 1, 3]


def made_up(schema, seed=1, maps=('room',)):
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
        return {'ap': ap[:4], 'equip_effect': pick(255, r.randrange(21)), 'statuses': [r.randrange(256) for _k in range(3)], 'element': pick(255, r.randrange(16)), 'kind': within << 4 | kind, 'values': v}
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
    made_up_limits(out, random.Random('%d limits' % seed)); out.update(neutral(out, MADE_UP_BAG)); out['look'] = made_up_look()[0]; out['menu_sounds'] = made_up_sounds()[0]
    for name, rows in made_up_more(schema, out, random.Random('%d more' % seed)).items(): out[name] = {'table': name, 'source': source, 'columns': MORE[name][0](schema), 'rows': rows}
    for name, rows in ff7_battle_made_up.more(schema, out, random.Random('%d battles' % seed)).items(): out[name] = {'table': name, 'source': source, 'columns': MORE[name][0](schema), 'rows': rows}
    out['materia']['rows'][10]['ap'] = [12, 60, 190, 500]                        # the first strike has all its five levels: the last one matters on the way
    r = random.Random('%d encounters' % seed); numbers = list(range(256)); r.shuffle(numbers)
    for name, cols, rows in (('field_random_table', MORE['field_random_table'][0](schema), [{'number': n} for n in numbers]), ('maps', {'map': 'text', 'title': 'text'}, [{'map': n, 'title': ''} for n in maps]),
                             ('encounters', dict(ff7_encounters.COLUMNS), ff7_encounters.made_up_rows(r, len(maps), len(out['battles']['rows'])))): out[name] = {'table': name, 'source': source, 'columns': cols, 'rows': rows}
    return out


def made_up_limits(out, r):
    """The columns of the limits in the tables of the characters, so that they mean something: two or three breaks a level, one in the last, numbers a test reaches."""
    for row in out['characters']['rows']:
        there = [1, 1, r.randrange(2)] * 3 + [1, 0, 0]; row['limits'] = [128 + r.randrange(MADE_UP_LIMITS) if x else 255 for x in there]; row['kills'] = sorted(r.randrange(1, 300) for _k in range(2))
        row['uses'] = [r.randrange(1, 12) if there[3 * (k // 2) + 1 + k % 2] else 0xFFFF for k in range(6)]; row['limit_divisor'] = [r.randrange(40, 400) for _k in range(4)]
    for name in RECORDS:
        for row in out[name]['rows']: row.update({'limit_level': 1, 'limit_gauge': r.randrange(256), 'limits': 1, 'kills': r.randrange(40), 'uses': [r.randrange(4), 0, 0]})


MADE_UP_LIMITS, MADE_UP_SHOPS = 12, 5


def made_up_more(schema, out, r):
    """Rows for the tables of MORE the providers with a vector read."""
    attack = lambda i: {f['name']: r.randrange(1 << min(8, int(f['type'][1:]))) for f in schema['tables']['attacks']['fields']}
    things = [row['first'] + k for row in out['bag']['rows'] for k in range(row['many'])]; shops = []
    for i in range(MADE_UP_SHOPS):
        stones = [int(r.random() < .3) for _k in range(r.randrange(2, 7))]; shops.append({'name': 'Made-up shop %d' % i, 'place': '' if i == 3 else 'Nowhere %d' % i, 'kind': i, 'stones': stones, 'goods': [r.randrange(MADE_UP['materia']) if x else r.choice(things) for x in stones]})
    return {'limits': [{'name': 'Made-up limit %d' % i, 'help': 'Of no game.', **attack(i)} for i in range(MADE_UP_LIMITS)], 'shops': shops,
            'prices': [{'price': r.choice([0, 1, 2, r.randrange(3, 3000), r.randrange(3, 30000)])} for _k in range(max(things) + 1)], 'materia_prices': [{'price': r.choice([1, r.randrange(2, 20000)])} for _k in range(MADE_UP['materia'])]}


def write(folder, made):
    """Writes tables/NAME.json below ``folder``; returns {name: file} for the manifest."""
    os.makedirs(os.path.join(folder, 'tables'), exist_ok=True)
    listed = {}
    for name, t in made.items():
        listed[name] = 'tables/%s.json' % name
        with open(os.path.join(folder, listed[name]), 'w', encoding='utf-8', newline='\n') as f: json.dump(t, f, ensure_ascii=False, indent=1); f.write('\n')
    return listed


def example(folder):
    """Writes the made-up tables (seed 1) into the example module of docs/modules, one row a line; what is written there by hand stays: names of people and of the first things, tables of no kernel. Returns {name: file}."""
    made = made_up(F.data('schemas/ff7_psx.json'), 1); listed = {}
    def held(name):
        path = os.path.join(folder, 'tables', name + '.json')
        if not os.path.exists(path): return None
        with open(path, encoding='utf-8') as f: return json.load(f)
    old = held('characters'); del made['new_game_characters']
    if old: t = made['characters']; t['columns'] = {**old['columns'], **t['columns']}; t['source'] = old['source']; t['rows'] = [{**by_hand, **row, 'name': by_hand['name']} for row, by_hand in zip(t['rows'], old['rows'])]
    old = held('items')
    if old:                                                                    # the first three were there before the rest: a name, a kind and a price of their own
        t = made['items']; t['columns'] = {**t['columns'], 'kind': 'u8', 'price': 'u32'}
        for i, row in enumerate(t['rows']): row.update({'kind': i % 3, 'price': 50 * i + 50}); row.update({k: old['rows'][i][k] for k in ('name', 'kind', 'price', 'not_allowed')} if i < 3 else {})
    for name, t in made.items():
        listed[name] = 'tables/%s.json' % name; line = lambda x: json.dumps(x, ensure_ascii=False)
        if name in ('look', 'menu_sounds') and held(name): continue
        with open(os.path.join(folder, listed[name]), 'w', encoding='utf-8', newline='\n') as f:
            f.write('{"table": %s,\n "source": %s,\n "columns": %s,\n "rows": [\n%s\n ]}\n' % (line(name), line(t['source']), line(t['columns']), ',\n'.join('  ' + line(row) for row in t['rows'])))
    return listed


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('disc', nargs='?', help='a disc image of Final Fantasy VII (USA), or its folder of files')
    p.add_argument('--plan', action='store_true', help='print the tables and their columns')
    p.add_argument('--out', help='the folder of the module: tables are written into FOLDER/tables')
    p.add_argument('--made-up', type=int, metavar='SEED', help='numbers of no game instead of a disc')
    p.add_argument('--example', metavar='FOLDER', help='writes the made-up tables into the example module (docs/modules/example)')
    a = p.parse_args()
    if a.example: print('%d tables' % len(example(a.example))); return 0
    if a.plan:
        print(plan(F.data('schemas/ff7_psx.json'))); return 0
    if (not a.disc and a.made_up is None) or not a.out: p.error('a disc (or --made-up SEED) and --out are needed, or --plan')
    made = made_up(F.data('schemas/ff7_psx.json'), a.made_up) if a.made_up is not None else tables(F.Game(a.disc)); listed = write(a.out, made)
    for name, t in made.items(): print('%-16s %3d rows, %2d columns -> %s' % (name, len(t['rows']), len(t['columns']), listed[name]))
    print('for module.json: "sources": %s' % json.dumps({'game': GAME, 'edition': made['items']['source']['edition']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
