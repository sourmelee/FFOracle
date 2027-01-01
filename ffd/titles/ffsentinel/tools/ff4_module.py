#!/usr/bin/env python3
"""Final Fantasy IV as a game module (`module/1`): the recipe, and the builder that follows it on the owner's machine.

  python3 -B tools/ff4_module.py --plan                               # the recipe: every table, column and folder, and where each comes from
  python3 -B tools/ff4_module.py --root ROOT --out DIR/modules/ff4-advance    # build the module from the owner's files (never inside a repository)
  python3 -B tools/ff4_module.py --gba ROM.gba --out DIR/modules/ff4-advance --only tables,monsters
  python3 -B tools/ff4_module.py --root ROOT --check                  # build the tables in memory, run the format's checker over them
  python3 -B tools/ff4_module.py --root ROOT --look psp --out DIR/modules/ff4-psp     # the second module: the same numbers, seen and heard as on PSP

Built from Final Fantasy IV Advance (USA): its tables hold every row of the cartridge under the cartridge's numbers and add its own behind
them, and its words are English. Every table carries a column `lead`: the row's number in the Japanese Super Famicom cartridge
(data/ff4_concord.json), so that maps, scenes and saves of any other version can be carried over by number. Files are named as the game
names things (docs/modules/format.md): a monster by its name, a song by its title; what the game does not name says so and keeps its number.

The module is the owner's game: it stays on his machine and is never committed. This file holds no word, number or picture of the game.
Two modules (owner, 2026-12-29): `ff4-advance` as above, and `ff4-psp` with the same tables, whose monsters and songs come from the PSP disc
(The Complete Collection keeps its tables inside an encrypted program, so its numbers are Advance's; data/ff4_concord.json says which file is
which). Its songs come in both sets, the new arrangement and the Super Famicom style; they become Ogg when `ffmpeg` is on the machine.

People, chests and doors are read by tools/ff4_people.py, for both modules from Advance's lists and scripts. What it does not build yet: the
worlds, scenes, the second level of a map (bridges) and Advance's songs as sound (they are written as MIDI). Evidence and state: docs/games/ff4-module.md. Standard library only.
"""
import argparse, glob, json, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_people, module_people, module_pictures, module_ways
EDITION = {'game': 'ff4', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'backdrops', 'tilesets', 'maps', 'music')
START = 30                                                                    # the map of Advance a test begins on: the town of Baron
#: module table: (tables of data/ff4_gba.json whose rows are laid side by side, kind of name, kind of the concordance)
PLAIN = {'monsters': (('monsters', 'monster_drops', 'monster_elements'), 'monsters', 'monsters'),
         'items': (('items', 'equipment_effects'), 'items', 'items'),
         'equipment': (('equipment',), None, 'items'),
         'spells': (('spells',), 'spells', 'spells'),
         'characters': (('members',), 'members', 'characters')}
RULESET = {'name': 'ff4', 'party': {'active': 5, 'reserve': 9, 'parties': 1}, 'turns': 'ff4-atb', 'growth': ['ff4-levels'], 'abilities': ['ff4-magic'],
           'resources': ['mp', 'items'], 'equipment': 'ff4-equipment', 'battle': 'ff4-battle', 'monsters': 'ff4-ai',
           'menus': ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
#: rows of Advance's members that the game's list of names does not reach: (the row whose name it bears, our word for the form). Row 12 starts at level 1 with
#: 600 HP and is row 9 of the cartridge, the paladin; row 13 starts with the values of row 3; row 14 (level 50, 2,943 HP) is row 13 of the cartridge and bears the 13th name.
FORMS = {12: (0, 'paladin'), 13: (3, 'grown'), 14: (12, '')}
#: songs of the PSP disc that Advance's list of the makers' names (songs 151 to 197) does not name in the same letters: BGM_FINALBATT there, the two that follow
#: BGM_EPILOGUE1 [HIGH], and the last dungeon's: song 200 of Advance is the song of the seventeen maps of the Lunar Subterrane and no other file fits them [MEDIUM]
MORE_SONGS = {'BGM_FINALBATTLE': 196, 'BGM_EPILOGUE2': 198, 'BGM_EPILOGUE3': 199, 'BGM_LASTDUN': 200}
LEVEL = ('unknown_0', 'unknown_1', 'unknown_2', 'unknown_3', 'exp', 'strength', 'agility', 'vitality', 'wisdom', 'will')
PLAN = """The recipe of the modules `ff4-advance` and `ff4-psp` (source of every table but the PSP's songs: Final Fantasy IV Advance, USA; rows keep the game's numbers)

tables/                 written as JSON and packed into tables.ffmd
  monsters              name, picture; the rows of monsters, monster_drops, monster_elements side by side; lead
  items                 name; the rows of items and equipment_effects; lead
  equipment             item (the same number in items); the row of equipment; lead
  spells                name (empty where the game has none); the row of spells; lead
  characters            name, face, fighter; the row of members (level, HP, MP, five stats, what is worn at the start); lead
  levels                character, level, experience to the next, the five stats after it, four bytes not named yet
  spell_lists           character, list (0 to 3), the spells known at the start
  spells_learned        character, list, level, spell
  formations            the row of formations; monsters, x, y, kind and last word of each monster as lists; lead
  shops                 kind, items
  figures               the walking figure of each member: name, cell, foot, the columns of the walk, ticks (docs/modules/format.md)
  maps                  name (the place), map (the name of its file in maps/); lead; song (docs/modules/format.md, "Songs on the maps"): the song that the map of the
                        same number in the Japanese cartridge names, as the number of Advance's song with the same melody; -1 where Advance has a map the cartridge
                        has not. Where Advance itself keeps the song of a map is not found. Needs that cartridge (--snes)
  songs                 name, file; lead (the song of the cartridge with the same melody)
  texts                 en; lead (the message of the cartridge, in the one row of numbers of tools/ff4_events.py); the row is the number scripts use
monsters/NAME.png       pictures 0 to 282 by the monster's name; changed forms, summons and parts as unnamed-NUMBER
faces/NAME.png          a sheet of the twelve faces of each character
figures/NAME-battle.png the fifteen poses of each character in battle; figures/unnamed-NUMBER.png the walking figures (the game names none)
backdrops/unnamed-N.png the 22 grounds of battle
maps/NAME.json, .map    every map with its two planes of squares and its walls; tilesets/NAME-1.png (-2): the squares the map uses, 16 dots, tile 0 left empty
figures/NAME.png        the member as a walking figure: four rows (up, down, left, right), column 0 stands
music/NAME.mid          songs by their title in the game's own list, else by the makers' name

`ff4-psp` (--look psp): the same tables; monsters/NAME.png from the PSP disc's pictures of the same number; songs: name, file, file_old (the
Super Famicom style, where the disc has it), number (the song of Advance), lead, loop_first, loop_last, repeats (0: the disc's file has no
loop and is played once), old_first, old_last (the loop of the older style); music/NAME.ogg and NAME-sfc.ogg;
texts: en, fr, ja from the disc's text that the same command of the same script shows, psp (its number there, or -1 and Advance's English).
faces/NAME.png (one face), figures/NAME-battle.png (the sheet of the member in battle), figures/unnamed-N.png (the walking figure N of
Advance's people from 15 on: the disc's fChara_N+1, below that fChara_N), backdrops/unnamed-N.png, tilesets/NAME.png (the sheets of tiles under the disc's own names); maps:
map is the disc's own name of the map, place the file that holds its tiles.

people, talk, exits, chests (both, 2026-12-30): who is on each map in a new game, what they say, the doors and the chests, in the columns every
module shares (docs/modules/format.md); read by tools/ff4_people.py from Advance. The disc's maps leave the chests out: BOXES says which of its
nine is drawn. chests.formation (ours): the fight that waits inside, -1 none.

Column names are those of data/ff4_gba.json; a field without a name there is unknown_N. Not built yet: the worlds, scenes/, effects/, icons/,
sounds/; Advance's songs as sound.
"""


#: pose of a member in battle as the makers name it (0x6DC968 of the cartridge, `ff4 advance` in data/picture_names.json) -> cell of a character's sheet
FIGHTS = {'ready': 'waits', 'guard': 'guards', 'step': 'strides', 'bare hands': 'strikes', 'knocked down': 'kneels', 'hit': 'is hit', 'magic 1': 'chants', 'magic 2': 'chants on',
          'sword, left': 'arm raised', 'victory': 'cheers', 'dead': 'lies', 'sword, right': 'walks on'}
#: cell -> place on a sheet bchara_4_N of the PSP disc, five a row, by sight [MEDIUM]; place 12 is the member's own command
FIGHTS_PSP = {'waits': 0, 'guards': 1, 'strides': 2, 'walks on': 3, 'kneels': 4, 'is hit': 5, 'chants': 6, 'chants on': 7, 'strikes': 8, 'arm raised': 13, 'cheers': 14, 'lies': 11}


#: the song on foot of each world, by its number in the Japanese cartridge (00/8D8F); the second Overworld, which that cartridge has not, takes the first's [MEDIUM]
WORLD_SONGS = {0: 13, 1: 6, 2: 49, 350: 13}
#: pictures fChara_N of the PSP disc that hold only a red cross
CROSSES = (231, 232, 233, 238)
#: the chest of the PSP disc (mo_takarabako_N of data/FPC.lzs, shut and open) for a chest of Advance: (its place's look, its square) -> N. The disc's maps leave the chests out and its
#: program is closed, so which one stands where is told by the colours of Advance's (MEDIUM)
BOXES = {(2, 41): 2, (19, 41): 2, (7, 76): 1, (9, 76): 1, (14, 76): 1, (26, 76): 3, (12, 76): 2, (11, 94): 1, (10, 94): 1, (24, 2): 5, (23, 34): 1, (22, 34): 1, (15, 13): 8, (16, 13): 9, (6, 65): 6, (21, 65): 5}
#: figures of Advance with six pictures and more that do not turn: three crystals and a spark
THINGS = (141, 142, 143, 211)


def poses_advance():
    if not hasattr(poses_advance, 'names'):
        with open(os.path.join(HERE, '..', 'data', 'picture_names.json'), encoding='utf-8') as f: poses_advance.names = json.load(f)['ff4 advance']['poses']
    return poses_advance.names


def keyed(dots):
    """RGBA where a picture without clear dots has the colour of its first dot made clear."""
    if any(dots[k] != 255 for k in range(3, len(dots), 4)): return bytes(dots)
    key = bytes(dots[:4]); return b''.join(b'\0\0\0\0' if dots[k:k + 4] == key else bytes(dots[k:k + 4]) for k in range(0, len(dots), 4))


def slug(text, number, taken):
    """A file name of a module from a name of the game: small letters, digits and hyphens. No name: unnamed-NUMBER. A second of the same name: NAME-NUMBER."""
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')
    if not s or not s[0].isalnum(): s = 'unnamed-%d' % number
    if s in taken: s = '%s-%d' % (s, number)
    taken.add(s); return s[:60]


def kind(values):
    """The narrowest whole number that holds every value of a column."""
    lo, hi = min(values, default=0), max(values, default=0)
    for name, a, b in (('u8', 0, 255), ('i8', -128, 127), ('u16', 0, 65535), ('i16', -32768, 32767), ('u32', 0, 2 ** 32 - 1), ('i32', -2 ** 31, 2 ** 31 - 1)):
        if a <= lo and hi <= b: return name
    raise ValueError('a value does not fit 32 bits')


def plain(name): return re.sub(r'^(byte|word)_', 'unknown_', name)


def loop(riff):
    """(first, last sample) of the loop a RIFF file names in its `smpl` part, or (-1, -1)."""
    p = 12
    while p + 8 <= len(riff):
        kind, size = riff[p:p + 4], struct.unpack_from('<I', riff, p + 4)[0]
        if kind == b'smpl' and size >= 60 and struct.unpack_from('<I', riff, p + 36)[0]: return struct.unpack_from('<2I', riff, p + 52)
        p += 8 + size + (size & 1)
    return -1, -1


class Builder:
    def __init__(self, rom, psp=None, snes=None):
        import ff4_gba_media, ff4_concord, ff4_worlds
        self.r = ff4_gba_media.Media(rom); self.c = ff4_concord.Concord(); self.names = {}; self.squares = {}; self._disc = self._scenes = None; self._boxes = {}; self.psp = None; self.id = 'ff4-advance'; self.snes = None
        if snes:
            import ff4_rom
            self.snes = ff4_rom.Rom(snes)
        if psp:
            import ff4_psp
            self.psp = ff4_psp.Archive(psp); self.id = 'ff4-psp'; self.ogg = shutil.which('ffmpeg')
        self.worlds = ff4_worlds.Worlds(self.r, self.psp)
        self.source = lambda where: {**EDITION, 'from': where}

    def lead(self, what, n):
        v = self.c.back(what, n, 'gba-usa'); return -1 if v is None else v

    def song_of(self, lead):
        """The song (its number in Advance) of a map by its number in the Japanese cartridge; 0, which is no song here, for that cartridge's silence and
        its number 68, behind the songs (one map, a waterfall); -1 where nothing is known."""
        if lead < 0 or not self.snes: return -1
        return self.melody(self.snes.map_info(lead)['song'])

    def melody(self, n):
        """The song of Advance with the melody of song `n` of the Japanese cartridge."""
        to = self.c.d['kinds']['songs']['editions']['gba-usa']['to']
        return 0 if not n or n >= len(to) else -1 if to[n] is None else to[n]

    def table(self, name, columns, rows, where):
        """A table as written. `columns`: {name: kind}, or None to work the kinds of plain numbers out."""
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k not in kinds: kinds[k] = kind([row[k] for row in rows])
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    def title(self, what, i):
        """The game's name of a row; a member's later form bears the name of the member."""
        return self.r.name(what, FORMS[i][0] if what == 'members' and i in FORMS else i) or ''

    def named(self, what, count):
        """{row: file name} of a kind of thing, once."""
        if what not in self.names:
            taken = set(); form = lambda i: ' ' + FORMS[i][1] if what == 'members' and i in FORMS else ''
            self.names[what] = [slug(self.title(what, i) + form(i), i, taken) for i in range(count)]
        return self.names[what]

    def tables(self):
        r = self.r; T = {}
        for name, (parts, names, concord) in PLAIN.items():
            n = min(r.count(p) for p in parts); rows = []; files = self.named(names, n) if names else None
            for i in range(n):
                row = {}
                if names: row['name'] = self.title(names, i)
                if name == 'monsters': row['picture'] = files[i] + '.png' if not self.psp or 'data/menu/monster/ms_%03d.lzs' % i in self.psp.files else ''
                if name == 'characters': row['face'] = files[i] + '.png'; row['figure'] = i
                if name == 'equipment': row['item'] = i
                for p in parts: row.update({plain(k): v for k, v in r.row(p, i).items()})
                if concord: row['lead'] = self.lead(concord, i)
                rows.append(row)
            text = {'name': 'text', 'picture': 'text', 'face': 'text', 'item': 'ref:items', 'figure': 'ref:figures'}
            T[name] = self.table(name, {k: v for k, v in text.items() if rows and k in rows[0]}, rows, ', '.join(parts) + ' of data/ff4_gba.json')
        people = self.named('members', r.count('members'))                      # who walks: the figure of a member has the member's number (seven looked at)
        T['figures'] = self.table('figures', *module_pictures.table(people),
                                  'the members, each a sheet as Dimensions lays its own out (tools/module_pictures.py): ' + ('fChara_N of data/FPC.lzs and bchara_4_N of data/battle/BattleFF4Char.lzs of the PSP disc' if self.psp else 'the figures 0 to 14, two pictures a way, and their poses in battle, each dot doubled'))
        levels, lists, learned = [], [], []
        for m in range(14):
            for row in r.levels(m): levels.append({'character': m, 'level': row[0], **dict(zip(LEVEL, row[1:]))})
            for k, (known, later) in sorted(r.lists(m).items()):
                lists.append({'character': m, 'list': k, 'spells': list(known)}); learned += [{'character': m, 'list': k, 'level': lv, 'spell': s} for lv, s in later]
        T['levels'] = self.table('levels', {'character': 'ref:characters'}, levels, 'levels, first_levels')
        T['spell_lists'] = self.table('spell_lists', {'character': 'ref:characters', 'spells': 'list:ref:spells'}, lists, 'spell_lists')
        T['spells_learned'] = self.table('spells_learned', {'character': 'ref:characters', 'spell': 'ref:spells'}, learned, 'spells_learnt')
        rows = []
        for i in range(r.count('formations')):
            f = r.formation(i); rows.append({**{plain(k): v for k, v in r.row('formations', i).items()}, 'monsters': [x[0] for x in f], 'x': [x[1] for x in f], 'y': [x[2] for x in f],
                                             'kind': [x[3] for x in f], 'last': [x[4] for x in f], 'lead': self.lead('formations', i)})
        T['formations'] = self.table('formations', {'monsters': 'list:ref:monsters', 'x': 'list:u8', 'y': 'list:u8', 'kind': 'list:u16', 'last': 'list:u16'}, rows, 'formations, formation_monsters')
        rows = [dict(zip(('kind', 'items'), r.shop(i))) for i in range(r.count('shops'))]
        T['shops'] = self.table('shops', {'items': 'list:ref:items'}, rows, 'shops')
        scenes = {int(k): v for k, v in self.scenes().items()}; taken = set(); rows = []
        for m in range(r.count('maps')):
            place = r.place(m); own = scenes.get(m, '').split('/')[-1] if self.psp else ''
            whole = bool(own) if self.psp else self.has_map(m)
            row = {'name': place, 'map': (slug(own, m, taken) if own else slug('%s %d' % (place or 'unnamed', m), m, taken)) if whole else '', 'lead': self.lead('maps', m)}
            if self.psp: row['place'] = scenes.get(m, '').split('/')[0]
            if self.snes: row['song'] = self.song_of(row['lead'])
            if m in self.worlds.WORLDS:
                row['map'] = slug(self.worlds.WORLDS[m][3] if self.psp else self.worlds.WORLDS[m][1], m, taken)
                if self.psp: row['place'] = self.worlds.WORLDS[m][2][5:-4]
                if self.snes: row['song'] = self.melody(WORLD_SONGS[m])
            rows.append(row)
        T['maps'] = self.table('maps', {'name': 'text', 'map': 'text', 'place': 'text'} if self.psp else {'name': 'text', 'map': 'text'}, rows,
                               'the maps of Advance; name: the place as the game writes it; map: the name of its file in maps/, empty where none is built' + ('; place: the file of the PSP disc that holds its tiles and figures (data/ff4_psp.json)' if self.psp else '')
                               + ('; song: what the map lead of the Japanese cartridge names, as the number of the song with the same melody' if self.snes else ''))
        between = self.c.d.get('between', {}).get('gba-usa>psp-usa', {}).get('texts', {}); rows = []
        if self.psp: import ff4_psp; words = ff4_psp.Texts(self.psp)
        for i in range(r.d['text']['count']):
            try: en = r.text(i)
            except Exception: en = ''
            row = {'en': en, 'lead': self.lead('messages', i)}
            if self.psp:
                p = between.get(str(i)); row['psp'] = -1 if p is None else p
                if p is not None: row['en'] = words.text(p, 'en')
                row['fr'] = words.text(p, 'fr') if p is not None else ''; row['ja'] = words.text(p, 'jp') if p is not None else ''
            rows.append(row)
        T['texts'] = self.table('texts', {'en': 'text', 'fr': 'text', 'ja': 'text'} if self.psp else {'en': 'text'}, rows, 'the texts as the scripts of Advance number them' + ('; en, fr, ja: the text of the PSP disc that the same command of the same script shows (psp), where one is found' if self.psp else ''))
        places = [m for m, x in enumerate(T['maps']['rows']) if x['map'] and m not in self.worlds.WORLDS]
        P, talk, C, self.looks = ff4_people.Dwellers(r).tables(places, lambda i: rows[i]['en'], len(people), self.turning)
        self.drawn = [(ff4_people.name_of(f, look, f + 1 if self.psp and f >= 15 else f), *self.drawn_as(f, look)) for f, look in self.looks]
        T['figures']['rows'] += [{'name': name, 'walk': walk, 'ticks': ticks} for name, _sheet, walk, ticks in self.drawn]
        T['people'] = self.table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P), 'keeps': 'list:u16'}, P, 'the people of each map in a new game (tools/ff4_people.py) in the columns every module shares; kind, number (the figure), floor, script and place are the game\'s own')
        T['talk'] = self.table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what people say in a new game, page by page: their scripts, followed with every flag at 0 up to a scene, a question, a shop or a fight')
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32'}, ff4_people.Dwellers(r).exits(places, self.worlds),
                                'the doors of each map and the ways from the worlds into them; to_number: the map as the game writes it, to_map: its row, -1 where the module has not that map; ' + module_ways.SAYS)
        T['chests'] = self.table('chests', module_people.kinds(module_people.CHEST_COLUMNS, C), C, 'the chests of each map in the columns every module shares; mark: the flag by which the game remembers it; formation: who guards it, -1 nobody')
        if self.psp:
            end = '.ogg' if self.ogg else '.at3'
            rows = [{'name': title, 'file': f + end, 'file_old': f + '-sfc' + end if old else '', 'number': number, 'lead': lead, 'loop_first': first, 'loop_last': last, 'repeats': int(first >= 0),
                     **dict(zip(('old_first', 'old_last'), loop(self.psp.file('sound/SFC/%s.at3' % made)) if old else (-1, -1)))} for made, title, f, old, number, lead, first, last in self.songs_psp()]
            T['songs'] = self.table('songs', {'name': 'text', 'file': 'text', 'file_old': 'text'}, rows, 'the files of sound/ and sound/SFC/ of the PSP disc; number: the song of Advance with the same name of its makers')
            T['songs']['source'] = {'game': 'ff4', 'edition': 'psp-usa', 'from': T['songs']['source']['from']}
        else: T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': n, 'file': f + '.mid', 'number': i, 'lead': self.lead('songs', i)} for i, n, f in self.songs()], 'the songs from 151 on, song_names')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': len(T['items']['rows']), 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [],
                                       "a new game's bag is not read for this game: no row is written, which does not say that the bag is empty")
        return T

    def has_map(self, m):
        h = self.r.row('maps', m)
        if not h['layout'] or h['layout'] == 0xFFFF: return False
        try: w, n, L, _f = self.r.layout(m)
        except Exception: return False
        return 0 < w <= 1024 and 0 < n <= 1024 and bool(L) and len(L[0]) == w * n

    @staticmethod
    def walls(marks, w, h):
        """The lines of walls and a place to start from what each square does: 1 in the low four bits (below 0x20) is closed, 0x20 to 0x3E a chest; the
        start is the free square nearest the middle."""
        closed = lambda v: (v < 0x20 and v & 15 == 1) or 0x20 <= v <= 0x3E
        rows = [''.join('#' if marks and closed(marks[y * w + x]) else '.' for x in range(w)) for y in range(h)]
        free = [(abs(x - w // 2) + abs(y - h // 2), y, x) for y in range(h) for x in range(w) if rows[y][x] == '.']
        return rows, (min(free)[2], min(free)[1]) if free else None

    def numbered(self, m):
        """(planes from back to front, {square: its number on the map's own sheets}, {(x, y) of a chest: number of the square with the chest open}, {number: the squares lying in it from back to front}).
        An opened chest is a square of its own: the program puts another square on the chest's plane (0x529E0), and what the module draws lies over the whole square."""
        r = self.r; h = r.row('maps', m); squares = r.look(h['look'])[2]; w, _n, L, F = r.layout(m)
        use = [k for k in (0, 1) if h['flags'] >> k & 1 and k < len(L)] or [0]; L = {k: L[i] for i, k in enumerate(use)}; use.reverse(); layers = [L[k] for k in use]      # only the planes shown are stored, in order; the one behind first
        number = {v: i + 1 for i, v in enumerate(sorted({v for layer in layers for v in layer if v < len(squares)}))}; opened = {}; made = {}
        for c in r.chests(m) if F and h['chests'] else ():
            plane = 0 if c['layer'] == 1 else 1
            if not c['open'] or plane not in use: continue
            for i in (i for i, v in enumerate(F[0]) if v == c['square']):
                whole = tuple(c['open'] if k == plane else layer[i] for k, layer in zip(use, layers)); opened[i % w, i // w] = made.setdefault(whole, len(number) + 1 + len(made))
        return layers, number, opened, {v: k for k, v in made.items()}

    def map_advance(self, m, name, tilesets):
        """The map `m` of Advance as a map of a module, its squares on sheets of its own (NAME-1, NAME-2): a square of the game is a tile here."""
        import ff4_gba_media as M
        r = self.r; h = r.row('maps', m); pal, tiles, squares = r.look(h['look']); w, n, _L, F = r.layout(m); layers, number, _opened, made = self.numbered(m); sheets = []
        at = {i: (v,) for v, i in number.items()} | made; most = max(at)
        for k in range(most // 256 + 1):
            mine = [i for i in at if i // 256 == k]; c = M.Picture(256, 16 * (max(i % 256 for i in mine) // 16 + 1) if mine else 16)
            for t0 in mine:
                q = M.Picture(16, 16)
                for v in at[t0]:
                    for i, e in enumerate(squares[v] if v < len(squares) else ()):
                        t = (e & 0x3FF) - 0x200
                        if 0 <= t < len(tiles): q.tile(tiles[t], (i & 1) * 8, (i >> 1) * 8, (e >> 12) * 16, e & 0x400, e & 0x800)
                t0 %= 256
                for y in range(16): c.rows[t0 // 16 * 16 + y][t0 % 16 * 16:t0 % 16 * 16 + 16] = q.rows[y]
            big = M.Picture(512, 2 * len(c.rows))                                    # each dot doubled: FFSeraph's field walks squares of 32
            for y, row in enumerate(c.rows): line = bytes(v for v in row for _ in (0, 1)); big.rows[2 * y][:] = line; big.rows[2 * y + 1][:] = line
            M.save(tilesets, '%s-%d.png' % (name, k + 1), big, pal); sheets.append('%s-%d' % (name, k + 1))
        rows, start = self.walls(F[0] if F else None, w, n)
        if start is None: return None
        return {'map': name, 'size': [w, n], 'dots': 32, 'sheets': sheets, 'layers': [{'under': True, 'tiles': [[number.get(layer[y * w + x], 0) for x in range(w)] for y in range(n)]} for layer in layers],
                'walls': rows, 'start': {'x': start[0], 'y': start[1], 'facing': 'down'}}

    def chest_squares(self, c):
        """(what is drawn over chest `c` while it is shut, and when it was opened): numbers of squares of its map, 0 for none. On the PSP's maps there is only the ground, so both are drawn."""
        m = c['map']; at = c['x'], c['y']
        if not self.psp:
            if m not in self.squares: self.squares[m] = self.numbered(m)[2]
            return 0, self.squares[m].get(at, 0)
        if m not in self.squares:
            plan = self.plan_psp(m); self.squares[m] = {xy: plan['boxes'][n] for xy, n in self.boxes(m).items() if n in plan['boxes']} if plan else {}
        return self.squares[m].get(at, (0, 0))

    def boxes(self, m):
        """{(x, y): number of the disc's chest} of the chests of map `m` that Advance shows; what lies hidden in a pot or in the grass has no picture there either."""
        r = self.r; h = r.row('maps', m)
        if not h['chests']: return {}
        w, _h, L, F = r.layout(m); out = {}; L = dict(zip((k for k in (0, 1) if h['flags'] >> k & 1), L))
        for c in r.chests(m) if F else ():
            plane = 0 if c['layer'] == 1 else 1
            for i in (i for i, v in enumerate(F[0]) if v == c['square'] and c['open'] and plane in L): out[i % w, i // w] = BOXES.get((h['look'], L[plane][i]), 1)
        return out

    def plan_psp(self, m):
        """How map `m` of the disc is laid on sheets: file, map, set, parts (the game's own sheets it uses), number ({tile: number} when it gets sheets of its own, else None), boxes ({chest: (shut, open)})."""
        import ff4_psp_media as P
        if self._scenes is None: self._scenes = P.Scenes(self.psp), {int(k): v for k, v in self.scenes().items()}
        scenes, where = self._scenes
        if m not in where: return None
        file, own = where[m].split('/'); w, h, layers, _levels = scenes.layout(file, own); group = scenes.sets(file)[own]; parts = sorted({t >> 8 for k, layer in enumerate(layers) for t in layer if (t or not k) and t < 768})
        if not group or not parts or not 0 < w <= 1024 or not 0 < h <= 1024: return None
        if any('%s_%s.tm2' % (group, ('base', 'var', 'anm')[p]) not in scenes.inside(file) for p in parts): return None      # the set of this map is not told for sure: left out
        used = sorted({t for k, layer in enumerate(layers) for t in layer if (t or not k) and t < 768 and scenes.tile(file, group, t)[0] is not None}); kinds = sorted(set(self.boxes(m).values()))
        if len(used) + 2 * len(kinds) > 511: kinds = []
        number = {t: i + 1 for i, t in enumerate(used)} if (len(parts) > 2 or kinds) and len(used) <= 511 else None; first = len(used) + 1
        return {'file': file, 'own': own, 'group': group, 'parts': parts, 'number': number, 'boxes': {n: (first + 2 * i, first + 2 * i + 1) for i, n in enumerate(kinds)}}

    def box(self, n):
        """(shut, open) of the disc's chest `n`, each as 32 rows of RGBA."""
        if n not in self._boxes:
            import ff4_psp, ff4_psp_media as P
            u = self.psp.file('data/FPC.lzs'); (at, size), = [(a, z) for name, _k, a, z in ff4_psp.contents(u) if name == 'mo_takarabako_%d.tm2' % n]; d = P.tim2(u[at:at + size]).rgba()
            self._boxes[n] = [[bytes(d[256 * y + 128 * k:256 * y + 128 * k + 128]) for y in range(32)] for k in (0, 1)]
        return self._boxes[n]

    def map_psp(self, m, name, tilesets):
        """A map of the PSP disc as a map of a module: its tiles are those of the game's own sheets (SET-base, SET-var, SET-anm), 256 each, as the disc numbers them.
        A map that uses all three, or has chests to draw, gets sheets of its own with the tiles it uses (NAME-1, NAME-2), because the field holds two sheets a map today."""
        import ff4_psp_media as P
        plan = self.plan_psp(m)
        if plan is None: return None
        scenes = self._scenes[0]; file, group, parts, number = plan['file'], plan['group'], plan['parts'], plan['number']; w, h, layers, levels = scenes.layout(file, plan['own'])
        word = lambda t, k: 0 if (not t and k) or t >= 768 else parts.index(t >> 8) * 256 + (t & 255)
        sheets = [slug('%s_%s' % (group, ('base', 'var', 'anm')[p]), 0, set()) for p in parts]
        if number is not None:
            word = lambda t, k: number.get(t, 0) if (t or not k) else 0; sheets = []; cells = {i: scenes.tile(file, group, t)[0] for t, i in number.items()}
            for n, (shut, opened) in plan['boxes'].items(): cells[shut], cells[opened] = self.box(n)
            for s in range(max(cells) // 256 + 1):
                mine = [i for i in cells if i // 256 == s]; lines = max(i % 256 // 16 for i in mine) + 1 if mine else 1; dots = bytearray(512 * 4 * 32 * lines)
                for i in mine:
                    at = i % 256
                    for y in range(32): p = ((at // 16 * 32 + y) * 512 + at % 16 * 32) * 4; dots[p:p + 128] = cells[i][y]
                with open(os.path.join(tilesets, '%s-%d.png' % (name, s + 1)), 'wb') as f: f.write(P.png(512, 32 * lines, bytes(dots)))
                sheets.append('%s-%d' % (name, s + 1))
        rows, start = self.walls(levels[0] if levels else None, w, h)
        if start is None: return None
        return {'map': name, 'size': [w, h], 'dots': 32, 'sheets': sheets,
                'layers': [{'under': True, 'tiles': [[word(layer[y * w + x], k) for x in range(w)] for y in range(h)]} for k, layer in enumerate(layers)],
                'walls': rows, 'start': {'x': start[0], 'y': start[1], 'facing': 'down'}}

    @staticmethod
    def walk_psp(pic):
        """{cell: picture} of a sheet fChara_N of the PSP disc: cells of 32 x 32, laid out as Dimensions': three ways of three pictures, and beside them who fell, waves and shuts the eyes.
        None when the picture is not such a sheet; the second value are the cells right of them."""
        if pic.h != 96 or pic.w not in (128, 256): return None, []
        whole = pic.w, pic.h, bytes(pic.rgba()); cell = lambda row, col: module_pictures.cut(whole, 32 * col, 32 * row, 32, 32)
        poses = {name: cell(*at) for name, at in module_pictures.CELLS.items() if at[0] < 3 and 32 * at[1] < pic.w}
        if any(module_pictures.empty(poses[k]) for k in ('down', 'down step', 'down other step', 'up', 'left', 'left step')): return None, []
        return poses, [cell(r, c) for r in range(3) for c in range(5, pic.w // 32)]

    @staticmethod
    def walk_advance(pictures, colours):
        """The same of a figure of Advance, each dot doubled: its pictures 0, 1 look down, 2, 3 up, 4, 5 to the left, and of each pair the first stands; what follows are poses of events."""
        colours = colours + [(0, 0, 0)] * 16; picture = lambda k, mirror=False: module_pictures.doubled(pictures[k].rows, colours, mirror)
        return dict(zip(('down', 'down step', 'up', 'up step', 'left', 'left step'), map(picture, range(6)))), [picture(k) for k in range(6, len(pictures))]

    def pictures(self, f):
        """The pictures of figure `f` of Advance as RGBA, each dot doubled: 0, 1 down, 2, 3 up, 4, 5 to the left, further poses; a thing has fewer."""
        c, colours = self.r.figure(f); colours = colours + [(0, 0, 0)] * 16
        if f == ff4_people.HEARTH:                                               # twelve tiles that are three pictures of 16 x 16, not one of 32 x 24
            rows = c[0].rows; c = [[bytes(rows[8 * k + y][16 * half:16 * half + 16]) for half in (0, 1) for y in range(8)] for k in range(3)]
        else: c = [x.rows for x in c]
        return [module_pictures.doubled(rows, colours) for rows in c]

    @property
    def disc(self):
        """{number: (width, height, RGBA)} of the pictures fChara_N of the disc: N is the member's number up to 14, and from 15 on one more than Advance's number of the figure (the 210 that both
        have were laid beside each other). Four hold a red cross and are left out."""
        if self._disc is None:
            import ff4_psp, ff4_psp_media as P
            self._disc = {}
            for path in ['data/FPC.lzs'] + sorted(x for x in self.psp.files if x.startswith('data/CN_') and x.endswith('_char.lzs')):
                u = self.psp.file(path)
                for n, _kind, at, size in ff4_psp.contents(u) or ():
                    m = re.match(r'fChara_(\d+)\.tm2$', n)
                    if m and int(m.group(1)) not in self._disc and int(m.group(1)) not in CROSSES: pic = P.tim2(u[at:at + size]); self._disc[int(m.group(1))] = pic
        return self._disc

    def of_disc(self, f): return self.disc.get(f if f < 15 else f + 1)

    def turning(self, f):
        """Has figure `f` a picture for each side? None: this version has no picture of it at all."""
        if not self.psp: return len(self.pictures(f)) >= 6
        pic = self.of_disc(f); return None if pic is None else pic.h == 96

    def drawn_as(self, f, look):
        """(sheet, walk, ticks) of figure `f` as tools/ff4_people.py says it is drawn."""
        if not self.psp: return ff4_people.sheet_of(self.pictures(f), look)
        pic = self.of_disc(f); whole = pic.w, pic.h, bytes(pic.rgba()); poses, more = self.walk_psp(pic) if pic.h == 96 and pic.w >= 128 else (None, [])
        if poses and look[0] == 'walk': return module_pictures.sheet(poses, more, battle=False), [0, 1, 0, 2], look[1]            # three pictures a side, where Advance has two
        if pic.h == 96: cells = [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)] + ([(2, 3), (1, 4), (0, 4), (0, 3), (0, 5), (1, 5)] if f < 15 else [(0, 3)]); wide = high = 32   # the poses in Advance's order, by sight
        else:
            old = self.r.figure(f)[0][0]; wide, high = (2 * old.w, 2 * old.h) if old.w > 16 and pic.w % (2 * old.w) == pic.h % (2 * old.h) == 0 else (min(32, pic.w), pic.h); cells = [(row, k) for row in range(pic.h // high) for k in range(pic.w // wide)]
        have = [module_pictures.cut(whole, wide * k, high * row, wide, high) for row, k in cells if wide * (k + 1) <= pic.w]
        if look[0] == 'shows': look = 'shows', tuple((min(k, len(have) - 1), mirror) for k, mirror in look[1]), look[2]
        return ff4_people.sheet_of(have, look)

    def character(self, i, battle=None):
        """The sheet of member `i` (module_pictures.py). Advance: figure i and the member's fifteen poses, whose names are the makers' own; what Dimensions has no cell for (the two swings of a sword,
        the member's own command, the frog, the field's further poses) comes below. PSP: fChara_N of data/FPC.lzs, and `battle`, the sheet bchara_4_N: cells of 48 x 48, five a row, their meaning by sight."""
        if self.psp:
            import ff4_psp, ff4_psp_media as P
            u = self.psp.file('data/FPC.lzs'); (_n, _k, at, size), = [x for x in ff4_psp.contents(u) if x[0] == 'fChara_%03d.tm2' % i]; poses, more = self.walk_psp(P.tim2(u[at:at + size]))
            if battle is None: (_n, battle), = [x for x in self.battle_psp() if x[0] == i]
            poses.update({name: module_pictures.cut(battle, 48 * (k % 5), 48 * (k // 5), 48, 48) for name, k in FIGHTS_PSP.items()}); more = [module_pictures.cut(battle, 96, 96, 48, 48)] + more
        else:
            poses, more = self.walk_advance(*self.r.figure(i)); poses.update(zip(('eyes shut', 'waves wide', 'waves', 'fallen forward'), more)); more = more[4:]     # pictures 6 to 9 of a member, by sight
            fights = [module_pictures.doubled(c.rows, pal + [(0, 0, 0)] * 16) for c, pal in (self.r.fighter(i, k) for k in range(15))]
            names = [k for k in poses_advance() if k not in FIGHTS]; poses.update({cell: fights[poses_advance().index(name)] for name, cell in FIGHTS.items()}); more = [fights[poses_advance().index(k)] for k in names] + more
        return module_pictures.sheet(poses, more)

    def battle_psp(self):
        """(number, (width, height, RGBA)) of every sheet bchara_4_N of the disc; its flat ground, the colour of the first dot, is made clear."""
        import ff4_psp, ff4_psp_media as P
        u = self.psp.file('data/battle/BattleFF4Char.lzs')
        for n, _kind, at, size in ff4_psp.contents(u):
            m = re.match(r'bchara_4_(\d+)\.tm2$', n)
            if m: pic = P.tim2(u[at:at + size]); yield int(m.group(1)), (pic.w, pic.h, keyed(pic.rgba()))

    def scenes(self):
        """{map of Advance: 'file of the disc/name of the map there'} (data/ff4_psp.json)."""
        import ff4_concord
        return ff4_concord.other('data/ff4_psp.json#scenes')

    def songs_psp(self):
        """[(the makers' name, title, file name, in the old style too, song of Advance or -1, lead or -1, loop)] of the PSP disc's songs."""
        import ff4_concord
        made = {name: v for v, name in ff4_concord.made_names(self.r).items()}; a = self.psp; taken = set(); out = []
        old = {p[10:-4] for p in a.files if p.startswith('sound/SFC/')}
        for name in sorted(p[6:-4] for p in a.files if p.startswith('sound/') and p.count('/') == 1 and p.endswith('.at3')):
            v = made.get(name, MORE_SONGS.get(name, -1)); title = (self.r.song_name(v) or '') if v >= 0 else ''; title = '' if title == name else title
            lead = self.lead('songs', v) if name in MORE_SONGS else self.c.back('songs', name, 'psp-usa'); first, last = loop(a.file('sound/%s.at3' % name))
            out.append((name, title, slug(title or name, 0, taken), name in old, v, -1 if lead is None else lead, first, last))
        return out

    def songs(self):
        """[(number, title, file name)] of the songs that have notes."""
        taken = set(); out = []
        for i in range(self.r.MUSIC, self.r.NSONGS):
            if self.r.song(i)[4]: n = self.r.song_name(i) or ''; out.append((i, n, slug(n, i, taken)))
        return out

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy IV (%s)' % ('as on PSP' if self.psp else 'as on Advance'), 'author': 'built by tools/ff4_module.py from the owner\'s own files', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)] + ([{'game': 'ff4', 'edition': 'psp-usa'}] if self.psp else []), 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only):
        import ff4_gba_media as M, module_check
        r = self.r; made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        os.makedirs(out, exist_ok=True); T = self.tables()
        if 'tables' in only:
            folder('tables')
            fights = dict(self.battle_psp()) if self.psp else {}
            for i, n in enumerate(self.named('members', r.count('members'))): module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i, fights.get(i)))     # the table `figures` names these sheets, so they come with the tables
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy IV as a game module, built from your own copy of Final Fantasy IV Advance.\nIt is your game: keep it on your machine and give it to nobody.\n')
            made['tables'] = len(T)
        if self.psp:
            import ff4_psp, ff4_psp_media as P
            if 'monsters' in only:
                names = self.named('monsters', r.count('monsters')); made['monsters'] = 0
                for i, n in enumerate(names):
                    path = 'data/menu/monster/ms_%03d.lzs' % i
                    if path not in self.psp.files: continue
                    u = self.psp.file(path)
                    for k, (_n, _kind, at, size) in enumerate(x for x in ff4_psp.contents(u) if x[0].lower().endswith('.tm2')):    # a file may hold further pictures of the same monster
                        pic = P.tim2(u[at:at + size])
                        with open(os.path.join(folder('monsters'), n + ('-part%d' % (k + 1) if k else '') + '.png'), 'wb') as f: f.write(P.png(pic.w, pic.h, pic.rgba()))
                        made['monsters'] += 1
            if 'music' in only:
                made['music'] = 0
                for name, _t, f, old, *_ in self.songs_psp():
                    for path, out_name in (('sound/%s.at3' % name, f), ('sound/SFC/%s.at3' % name, f + '-sfc'))[:2 if old else 1]:
                        b = self.psp.file(path); target = os.path.join(folder('music'), out_name)
                        # ffmpeg counts the time of this kind of file wrongly (a tenth of the length): without asetpts the Ogg says it is that short, and its loop is cut
                        if self.ogg: subprocess.run([self.ogg, '-hide_banner', '-loglevel', 'error', '-y', '-i', 'pipe:0', '-af', 'asetpts=N/SR/TB', '-c:a', 'libvorbis', '-q:a', '5', target + '.ogg'], input=b, check=True)
                        else:
                            with open(target + '.at3', 'wb') as h: h.write(b)
                        made['music'] += 1
            people = self.named('members', r.count('members'))
            def inner(path, pattern):
                u = self.psp.file(path)
                for n, _kind, at, size in ff4_psp.contents(u):
                    m = re.match(pattern, n)
                    if m: yield int(m.group(1)), P.tim2(u[at:at + size])
            def put(kind, name, pic):
                with open(os.path.join(folder(kind), name + '.png'), 'wb') as f: f.write(P.png(pic.w, pic.h, pic.rgba()))
                made[kind] = made.get(kind, 0) + 1
            if 'faces' in only:                                               # face_4_NN: NN is the row of Advance's members (the first fifteen looked at); the rest belong to the Interlude
                for i, pic in inner('data/menu/menu_common_4.lzs', r'face_4_(\d+)\.tm2$'): put('faces', people[i] if i < len(people) else 'unnamed-%d' % i, pic)
            if 'figures' in only:                                             # who fights without being a member: the battle sheet as it is
                for i, (w, h, dots) in self.battle_psp():
                    if i < len(people): continue
                    with open(os.path.join(folder('figures'), 'unnamed-%d-battle.png' % i), 'wb') as f: f.write(P.png(w, h, dots))
                    made['figures'] = made.get('figures', 0) + 1
            if 'backdrops' in only:                                           # bb_NN: the ground of battle NN of Advance (four of the 22 looked at beside each other)
                for i in range(1, 23):
                    for _n, pic in inner('data/battle/bg/bb_%02d.lzs' % i, r'bb_(\d+)\.tm2$'): put('backdrops', 'unnamed-%d' % i, pic)
            if 'figures' in only or 'tilesets' in only or 'maps' in only:                       # the files of the places: sheets of tiles under the game's names, walking figures fChara_N
                seen = {}; again = 0
                for path in sorted(p for p in self.psp.files if p.startswith('data/CN_') and p.endswith('.lzs')):
                    walkers = path.endswith('_char.lzs')
                    if not (('figures' in only) if walkers else ('tilesets' in only or 'maps' in only)): continue
                    u = self.psp.file(path)
                    for n, _kind, at, size in ff4_psp.contents(u) or ():
                        if not n.lower().endswith('.tm2'): continue
                        b = u[at:at + size]; m = re.match(r'fChara_(\d+)\.tm2$', n)
                        if walkers and not m: continue
                        name = 'unnamed-%d' % int(m.group(1)) if walkers else slug(n[:-4], 0, set())             # from 15 on fChara_N is figure N - 1 of Advance
                        if name in seen:
                            again += seen[name] != hash(b); continue
                        seen[name] = hash(b); pic = P.tim2(b); poses, more = self.walk_psp(pic) if walkers else (None, [])
                        if poses: module_pictures.write(os.path.join(folder('figures'), name + '.png'), module_pictures.sheet(poses, more, battle=False)); made['figures'] = made.get('figures', 0) + 1; made['people as sheets of a character'] = made.get('people as sheets of a character', 0) + 1
                        else: put('figures' if walkers else 'tilesets', name, pic)
                made['same name, other picture'] = again
            if 'maps' in only:
                made['maps'] = 0; made['maps with three sheets'] = 0
                for m, row in enumerate(T['maps']['rows']):
                    if not row['map']: continue
                    one = self.worlds.built(m, row['map'], folder('tilesets')) if m in self.worlds.WORLDS else self.map_psp(m, row['map'], folder('tilesets'))
                    if one is None: made['maps left out'] = made.get('maps left out', 0) + 1; continue
                    module_check.map_written(row['map'], one, out)
                    with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                    with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                    made['maps'] += 1; made['maps with three sheets'] += len(one['sheets']) > 2; made['maps with sheets of their own'] = made.get('maps with sheets of their own', 0) + one['sheets'][0].startswith(row['map'] + '-')
            only = [k for k in only if k == 'tables']
        if 'maps' in only:
            made['maps'] = 0; made['maps with two sheets'] = 0
            for m, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one = self.worlds.built(m, row['map'], folder('tilesets')) if m in self.worlds.WORLDS else self.map_advance(m, row['map'], folder('tilesets'))
                if one is None: continue
                module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                made['maps'] += 1; made['maps with two sheets'] += len(one['sheets']) > 1
        if 'monsters' in only:
            names = self.named('monsters', r.count('monsters')); taken = set(names)
            for i in range(r.count('pictures')): M.save(folder('monsters'), (names[i] if i < len(names) else slug('', i, taken)) + '.png', *r.monster(i))
            made['monsters'] = r.count('pictures')
        people = self.named('members', r.count('members'))
        if 'faces' in only:
            for i, n in enumerate(people): M.sheet(os.path.join(folder('faces'), n + '.png'), [r.face(i, k) for k in range(12)], 12)
            made['faces'] = len(people)
        if 'figures' in only:
            F = r.figures(); made['people as sheets of a character'] = 0
            for k in range(len(F)):
                c, pal = r.figure(k); path = os.path.join(folder('figures'), 'unnamed-%d.png' % F[k][0])
                if len(c) >= 6 and (c[0].w, c[0].h) == (16, 16) and F[k][0] not in THINGS: module_pictures.write(path, module_pictures.sheet(*self.walk_advance(c, pal), battle=False)); made['people as sheets of a character'] += 1
                else: M.sheet(path, [(x, pal) for x in c], 8)                     # a thing, a ship, part of an effect
            made['figures'] = len(people) + len(F)
        if 'backdrops' in only:
            for i in range(1, 23): M.save(folder('backdrops'), 'unnamed-%d.png' % i, *r.scene(i), False)
            made['backdrops'] = 22
        if 'music' in only:
            for i, _n, f in self.songs():
                with open(os.path.join(folder('music'), f + '.mid'), 'wb') as h: h.write(r.song_midi(i))
            made['music'] = len(self.songs())
        if 'tables' in only:
            for name, sheet, _walk, _ticks in self.drawn: module_pictures.write(os.path.join(folder('figures'), name + '.png'), sheet)
            for c in T['chests']['rows']: c['closed'], c['opened'] = self.chest_squares(c)
            made['people'] = len(T['people']['rows']); made['chests that are seen to open'] = sum(c['opened'] > 0 for c in T['chests']['rows'])
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            begin = T['maps']['rows'][START]['map']
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, begin if begin and os.path.isfile(d('maps', begin + '.json')) else None), f, ensure_ascii=False, indent=1)
            m, tables = module_check.load(out, os.path.isdir(d('music')))
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(m))   # the card FFSeraph reads
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return made


def redrawn(folder, rom, every=8):
    """(maps equal, maps tried): every `every`th map of the Advance module drawn again from its own files (sheets, planes) against the reader's picture of that map."""
    import struct as S, zlib, ff4_gba_media as M
    def sheet(path, dots=16):
        with open(path, 'rb') as f: b = f.read()
        p = 8; d = b''
        while p < len(b):
            n, t = S.unpack('>I4s', b[p:p + 8]); c = b[p + 8:p + 8 + n]; p += 12 + n
            if t == b'IHDR': w, h = S.unpack('>II', c[:8])
            if t == b'IDAT': d += c
        raw = zlib.decompress(d); rows = [raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h)]
        if dots == 32:                                             # written with each dot doubled: the same picture at half the size, or nothing if a dot was not doubled
            if any(rows[y] != rows[y + 1] or rows[y][0::2] != rows[y][1::2] for y in range(0, h, 2)): return [b'' for _ in range(h // 2)]
            rows = [rows[y][0::2] for y in range(0, h, 2)]
        return rows
    r = M.Media(rom); same = tried = 0
    with open(os.path.join(folder, 'tables', 'maps.json'), encoding='utf-8') as f: rows = json.load(f)['rows']
    for m, row in enumerate(rows):
        path = os.path.join(folder, 'maps', row['map'] + '.json')
        if not row['map'] or not os.path.isfile(path) or m % every or m in (0, 1, 2, 350): continue      # the worlds: Worlds.redrawn
        with open(path, encoding='utf-8') as f: d = json.load(f)
        w, h = d['size']; sheets = [sheet(os.path.join(folder, 'tilesets', x + '.png'), d['dots']) for x in d['sheets']]; out = [bytearray(16 * w) for _ in range(16 * h)]
        for layer in d['layers']:
            for y in range(h):
                for x in range(w):
                    v = layer['tiles'][y][x]
                    if not v: continue
                    for k in range(16):
                        src = sheets[v >> 8][(v & 255) // 16 * 16 + k][(v & 255) % 16 * 16:(v & 255) % 16 * 16 + 16]; dst = out[y * 16 + k]
                        for j, c in enumerate(src):
                            if c: dst[x * 16 + j] = c
        tried += 1; same += [bytes(x) for x in out] == [bytes(x) for x in r.map_image(m)[0].rows]
    return same, tried


def check(rom, psp=None, snes=None):
    """Build the tables into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom, psp, snes); out = os.path.join(tmp, 'modules', b.id)
        if psp: b.ogg = None                                          # the songs are not written here, and only an Ogg is looked for
        made = b.write(out, ('tables',) if psp else ('tables', 'maps')); m, tables = module_check.load(out, not psp)
        again = None if psp else redrawn(out, rom); grounds = None if psp else [b.worlds.redrawn(m, tables['maps']['rows'][m]['map'], out) for m in b.worlds.WORLDS]; judged = module_pictures.judged(out)
        seen = True                                                   # a sheet whose every colour is see-through draws nothing: one sheet is asked
        if not psp:
            one = next(os.path.join(out, 'tilesets', f) for f in sorted(os.listdir(os.path.join(out, 'tilesets'))))
            with open(one, 'rb') as f: raw = f.read()
            at = raw.find(b'tRNS'); seen = at < 0 or any(raw[at + 4:at + 4 + int.from_bytes(raw[at - 4:at], 'big')])
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'spells', 'characters', 'formations', 'maps', 'songs', 'texts')}
        songs = {row['number'] for row in tables['songs']['rows']}; heard = [row.get('song', -1) for row in tables['maps']['rows']]
        names = b.named('monsters', 283); who, boxes, ways = (tables[k]['rows'] for k in ('people', 'chests', 'exits'))
        stand = (len(who), sum(p['moves'] for p in who), sum(bool(p['says']) for p in who), sum(p['figure'] is None for p in who), sum(p['over'] for p in who), sum(p['heals'] > 0 for p in who), T['talk'])
        lie = (len(boxes), len({c['mark'] for c in boxes}), sum(c['closed'] > 0 for c in boxes), sum(c['opened'] > 0 for c in boxes), sum(c['gil'] > 0 for c in boxes), sum(c['formation'] >= 0 for c in boxes)); lead_on = (len(ways), sum(e['to_map'] >= 0 for e in ways))
    return [('the checker of the format finds nothing wrong with the module; its sheets have colours one sees', seen, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', T == {'monsters': 283, 'items': 325, 'equipment': 230, 'spells': 308, 'characters': 15, 'levels': T['levels'], 'spell_lists': T['spell_lists'], 'spells_learned': T['spells_learned'], 'formations': 751, 'shops': 46, 'maps': 499, 'songs': 95 if psp else 69, 'texts': 6287, 'figures': 15 + len(b.looks), 'people': len(who), 'talk': stand[-1], 'chests': len(boxes), 'exits': len(ways), 'bag': 1, 'starting_bag': 0}, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 224, 'items': 256, 'spells': 176, 'characters': 14, 'formations': 512, 'maps': 306, 'songs': 48 if psp else 49, 'texts': 1214}, lead),
            ('who is on the maps in a new game: people and things, who walks, who says something, who is not seen, who is asked over a counter, who makes whole, pages of speech', stand == ((908, 176, 569, 122, 82, 20, 547) if psp else (1029, 191, 612, 121, 84, 20, 605)), stand),
            ('chests, marks, drawn shut, drawn open, with gil, with a fight', lie == ((500, 492, 429, 429, 17, 23) if psp else (536, 509, 0, 455, 19, 29)), lie),
            ('doors and ways from the worlds, and those to a map of the module', lead_on == ((1352, 1301) if psp else (1496, 1496)), lead_on),
            ('every monster has a file name of its own', len(set(names)) == 283 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names))),
            ('every sheet of a figure is laid out as Dimensions\' own, and those of the fifteen members have every cell of walk and battle', judged.get('sheets', 0) == judged.get('laid out as Dimensions\'') == T['figures'] and judged.get('with every cell of walk and battle') == 15 and judged.get('feet further apart in the step to the side', 0) >= 100, judged)] + ([
            ('maps built, and every eighth drawn again from the module\'s own files is the reader\'s picture dot for dot', made.get('maps') == 499 and again[0] == again[1] > 50, (made.get('maps'), again)),
             ('the ground of the four worlds, drawn from the module\'s own files, is the reader\'s picture square for square', all(x == y for x, y in grounds), grounds)] if not psp else []) + b.worlds.check() + (
            [('maps whose song the Japanese cartridge names: in all; with a song of the module; silent', [sum(n >= 0 for n in heard), sum(n > 0 and n in songs for n in heard), heard.count(0)] == [310, 307, 3],
              [sum(n >= 0 for n in heard), sum(n > 0 and n in songs for n in heard), heard.count(0)])] if snes else [])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--gba'); ap.add_argument('--psp', help='the PSP disc (.chd) or the folder with PAC0.BIN and PAC1.BIN'); ap.add_argument('--look', choices=('advance', 'psp'), default='advance')
    ap.add_argument('--snes', help="the Japanese cartridge (Super Famicom), which says what song each map has")
    ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    ap.add_argument('--modules', help='instead of --out: the folder that holds your modules (such as FFSeraph-modules-test/modules); the module is written into its own folder there')
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.modules and not a.out: a.out = os.path.join(a.modules, 'ff4-psp' if a.look == 'psp' else 'ff4-advance')
    if a.plan: print(PLAN); return 0
    rom = a.gba or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff4', 'gba', '*.gba')))), None)
    if not rom: ap.error('Final Fantasy IV Advance is needed: --gba ROM or --root ROOT')
    snes = a.snes or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff4', 'snes', '*Japan*.sfc')))), None)
    psp = None
    if a.look == 'psp':
        folder = os.path.join(a.root or '', 'Analysis', 'ff4', 'psp'); psp = a.psp or (folder if os.path.isfile(os.path.join(folder, 'PAC0.BIN')) else next(iter(sorted(glob.glob(os.path.join(folder, '*.chd')))), None))
        if not psp: ap.error('the PSP disc is needed: --psp DISC or --root ROOT')
    if a.check:
        bad = 0
        for what, ok, said in check(rom, psp, snes): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/ff4-advance or DIR/modules/ff4-psp, or --modules DIR/modules, is needed')
    inside = os.path.abspath(a.out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    only = [k for k in a.only.split(',') if k in KINDS]
    for k, v in Builder(rom, psp, snes).write(a.out, only).items(): print('%-10s %d' % (k, v))
    if not snes: print('The maps have no songs: the Japanese cartridge is needed for them (--snes ROM)')
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
    return 0


if __name__ == '__main__': sys.exit(main())
