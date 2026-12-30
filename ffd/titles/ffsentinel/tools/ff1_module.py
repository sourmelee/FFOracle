#!/usr/bin/env python3
"""Final Fantasy as a game module of FFSeraph (format module/1, docs/modules/format.md), built locally from the owner's own Famicom cartridge.

  python3 -B tools/ff1_module.py --plan                                         # what the recipe takes from where
  python3 -B tools/ff1_module.py --root ROOT --check                            # build the tables and maps into a folder of their own, check them, throw them away
  python3 -B tools/ff1_module.py --root ROOT --out DIR/modules/ff1-famicom      # the module
  ... --only tables,maps                                                        # some kinds only: tables, monsters, figures, backdrops, maps, music

ROOT holds `Analysis/ff1/nes/` with the Japanese cartridge (Rev 0A) and, if the owner has them, the American cartridge there (every name and text gets its English twin,
`name_en`, `en`) and *Dawn of Souls* in `Analysis/ff1/gba/` (each map gets the name of the place that game shows, for the Famicom shows none); or --nes, --english, --names.
The Japanese cartridge is the lead of this game's concordance (docs/games/ff1-concord.md), so a row's number is the game's own; the column `later` holds the number that the
WonderSwan Color and every version after it use (-1 or empty: none). The module is the owner's game: it is written outside every repository and never given on.
Read-only; standard library only. The class `Famicom` is shared with tools/ff2_module.py.
"""
import argparse, collections, functools, glob, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff3_module import rgba, twice
from ff4_module import slug, kind
import module_people, module_pictures, module_ways

KINDS = ('tables', 'monsters', 'figures', 'backdrops', 'maps', 'music')
MENUS = ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats']
#: titles of the songs as the players of the 3DS and PSP versions list them, by their number there, which is also that of Dawn of Souls (docs/games/ff1-concord.md, "Songs")
TITLES = dict(enumerate(('Prelude', 'Opening Theme', 'Cornelia Castle', 'Main Theme', 'Sunken Shrine', "Matoya's Cave", 'Town', 'Shop', 'Inn', 'Ship', 'Chaos Shrine', 'Dungeon', 'Menu Screen', 'Airship', 'Mount Gulg',
                         'Flying Fortress', 'Battle Scene', 'Victory', 'Ending Theme', 'Dead Music', 'Save Music', 'Church'), 1)) | {28: 'The Lute', 33: 'Key Item'}
PLAN = """The recipe of the module `ff1-famicom` (source: Final Fantasy, Famicom, Japan, Rev 0A; rows keep the game's numbers, the lead of data/ff1_concord.json)

  tables/monsters, acts, items, magic, spells, attacks, classes, levels, growth, formations, encounters, shops, start     the game's tables (data/ff1_nes.json), with the names
  tables/maps            the 61 maps and, last, the world: place, file in maps/, song, battles by chance
  tables/people, exits, chests, events      what stands on each map and what its squares do;  tables/persons: the 208 kinds of person, what each says and does
  tables/texts           the texts of the eight lists, Japanese, and English from the American cartridge when it is there;  tables/songs: the 24 songs
  tables/figures, characters      the twelve classes on the map and in battle, and the four classes the screen of a new party begins with
  tables/bag, starting_bag        the bag the format's provider items reads; a new game's is empty
  maps/, tilesets/       every map and the world on a sheet of its 128 squares, each dot doubled to squares of 32 (the field walks 32), rooms open; walls by what a square does
  monsters/, figures/, backdrops/, music/     the game's pictures and its songs as MIDI

A new game begins on the world before Cornelia, where the cartridge puts the party.
Not in the module yet: what people and squares do as scenes of the module's own form, closed rooms, ship, canoe and airship, sounds, battles' shows."""


def words(text, icons, before=False):
    """A name as the game writes it, its small picture (a sword, a shield) as a word behind it; other signs of the game are left out."""
    said = [icons[x] for x in re.findall(r'<([0-9A-F]{2})>', text or '') if x in icons]; plain = re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', '', text or '').replace('\u3000', ' ')).strip()
    return ' '.join([plain] + [w.capitalize() for w in said if w.lower() not in plain.lower().split()]).strip()


def plain_line(text): return re.sub(r'\s+', ' ', re.sub('\u2025+', '...', re.sub(r'<[^>]*>', '', (text or '').replace('/', ' ')))).strip()


def seen(w, h, rows):
    """(w, h, RGBA) of rows of colours of the console, None where nothing is drawn."""
    from ff3_nes_media import COLOURS
    look = {c: b'\0\0\0\0' if c is None else bytes(COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]) + b'\xff' for c in {c for row in rows for c in row}}; return w, h, b''.join(look[c] for row in rows for c in row)


class Famicom:
    """What the modules of the first two games share: tables with their sources, names, sheets, maps of squares of 16 dots, the folder that is written."""
    KINDS_OF_SOURCE = {}

    def table(self, name, columns, rows, where):
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k in kinds: continue
            v = [row[k] for row in rows]; kinds[k] = 'list:' + kind([x for one in v for x in one]) if isinstance(v[0], list) else kind(v)
        return {'table': name, 'source': {**self.EDITION, 'from': where}, 'columns': kinds, 'rows': rows}

    def later(self, what, n, text=False):
        v = self.c.to(what, n, 'wsc-japan'); return ', '.join(map(str, v)) if text else v[0] if v else -1

    def title(self, n):
        v = self.c.to('songs', n, 'gba-usa'); return self.titles.get(v[0], '') if v else ''

    def place(self, n):
        """The name of the place that Dawn of Souls shows on the map, empty without that cartridge or a partner."""
        v = self.c.to('maps', n, 'gba-usa') if self.dawn else []; return self.dawn.place(v[0]).replace('\u2019', "'") if v else ''

    def named(self, what, titles):
        if what not in self.names: taken = set(); self.names[what] = [slug(t, i, taken) for i, t in enumerate(titles)]
        return self.names[what]

    def songs(self, numbers, where):
        taken = set(); rows = []
        for i in numbers: t = self.title(i); rows.append({'name': t, 'number': i, 'file': slug('%s' % t, i, taken) + '.mid' if t else 'unnamed-%d.mid' % i, 'later': self.later('songs', i)})
        return self.table('songs', {'name': 'text', 'file': 'text', 'later': 'i32'}, rows, where + '; the game writes no titles: they are those of the later versions\' own player, by the concordance')

    def sheets(self, folder, name, squares):
        """One sheet of the 128 squares of a map, the first tile left empty, every dot doubled. `squares`: 128 times 16 rows of 48 bytes."""
        import ff4_psp_media
        none = [bytes(48)] * 16; tiles = [none] + list(squares); tiles += [none] * (-len(tiles) % 16); rgb = b''.join(b''.join(t[y] for t in tiles[k:k + 16]) for k in range(0, len(tiles), 16) for y in range(16))
        w, h, dots = twice(256, 16 * (len(tiles) // 16), rgba(rgb)); dots = bytearray(dots)
        for y in range(32): dots[4 * w * y:4 * w * y + 128] = bytes(128)
        with open(os.path.join(folder, name + '-1.png'), 'wb') as f: f.write(ff4_psp_media.png(w, h, bytes(dots)))

    def map_built(self, n, name, folder):
        """One map: its squares, its walls, where one enters. `grid(n)`: rows of squares 0 to 127, the pictures of the 128, whether a square is closed at a place, the entry."""
        rows, squares, closed, (x0, y0) = self.grid(n); w, h = len(rows[0]), len(rows); self.sheets(folder, name, squares); moved = 0
        walls = [''.join('#' if closed(v, x, y) else '.' for x, v in enumerate(row)) for y, row in enumerate(rows)]
        if not any('.' in line for line in walls): walls = ['.' * w] * h
        if walls[y0][x0] != '.': y0, x0 = min((abs(x - x0) + abs(y - y0), y, x) for y in range(h) for x in range(w) if walls[y][x] == '.')[1:]; moved = 1
        return {'map': name, 'size': [w, h], 'dots': 32, 'sheets': [name + '-1'], 'layers': [{'under': True, 'tiles': [[v + 1 for v in row] for row in rows]}], 'walls': walls, 'start': {'x': x0, 'y': y0, 'facing': 'down'}}, moved

    def walks(self, picture, ways):
        """The walk of a sheet from `picture(way, frame)`: frame 0 stands, frame 1 steps; up and down it is the same picture with the legs turned over."""
        out = {}
        for name, way in ways.items():
            for frame, step in ((0, ''), (1, ' step')):
                p = twice(*seen(16, 16, picture(way, frame)))
                if not module_pictures.empty(p): out[name + step] = p
        return out

    @functools.cached_property
    def faces(self):
        """{look: its walk} of everybody on the maps who is seen: drawn in the colours of the first map that has them."""
        out = {}
        for look, picture in self.looks():
            walk = self.walks(picture, self.WAYS)
            if 'down' in walk: walk.setdefault('up', walk['down']); walk.setdefault('left', walk['down']); out[look] = walk
        return out

    def figured(self, T, who, where):
        """The table `figures`: those who can be in the party, behind them everybody of the maps; and the figure of each of `people` by their look."""
        T['figures'] = self.table('figures', *module_pictures.table(who + ['unnamed-%d' % look for look in self.faces]), where + '; behind them everybody of the maps, by look'); at = {look: len(who) + i for i, look in enumerate(self.faces)}
        for p in T['people']['rows']: p['figure'] = at.get(p['look'])

    def manifest(self, tables, start=None):
        time, growth, magic, gear, battle, ai = self.RULES
        return {'format': 'module/1', 'id': self.id, 'title': self.TITLE + ' (Famicom)', 'author': "built by tools/%s_module.py from the owner's own files" % self.EDITION['game'], 'version': '1', 'saves': 1, 'local': True, 'sources': [dict(self.EDITION)],
                'ruleset': {'name': self.EDITION['game'], 'party': {'active': 4, 'reserve': 0, 'parties': 1}, 'turns': time, 'growth': [growth], 'abilities': [magic], 'resources': self.RESOURCES, 'equipment': gear, 'battle': battle, 'monsters': ai, 'menus': MENUS, 'look': 'ffseraph'},
                'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': self.PARTY, **({'map': start} if start else {})}}

    def write(self, out, only=KINDS):
        import ff4_psp_media, module_check
        made = collections.Counter(); d = lambda *p: os.path.join(out, *p); png = ff4_psp_media.png
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            for n, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one, moved = self.map_built(n, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                made['maps'] += 1; made['squares'] += one['size'][0] * one['size'][1]; made['squares closed'] += sum(line.count('#') for line in one['walls']); made['entries moved'] += moved
            begin = T['maps']['rows'][self.START]['map'] or None
        else:
            for row in T['maps']['rows']: row['map'] = ''
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(self.names['figures']): module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write(self.TITLE + ' as a game module, built from your own Famicom cartridge%s.\nIt is your game: keep it on your machine and give it to nobody.\n' % (' and your American one' if self.en else ''))
            made['tables'] = len(T); made['rows'] = sum(len(t['rows']) for t in T.values())
        if 'monsters' in only:
            for i, n in enumerate(self.names['monsters']):
                p = self.monster(i)
                if p is None: continue
                with open(os.path.join(folder('monsters'), n + '.png'), 'wb') as f: f.write(png(*seen(*p))); made['monsters'] += 1
        if 'figures' in only or 'tables' in only:                                 # the tables name them
            made['figures'] = len(self.names['figures']) + len(self.faces); made['figures without a picture'] = len(self.looks()) - len(self.faces)      # who is there and not seen
            for look, walk in self.faces.items(): module_pictures.write(os.path.join(folder('figures'), 'unnamed-%d.png' % look), module_pictures.sheet(walk, battle=False))
        if 'backdrops' in only:
            for g in range(16):
                with open(os.path.join(folder('backdrops'), 'unnamed-%d.png' % g), 'wb') as f: f.write(png(*seen(*self.battle.ground(g)))); made['backdrops'] += 1
        if 'music' in only:
            for row in T['songs']['rows']:
                b = self.midi(row['number'])
                if b is None: continue
                with open(os.path.join(folder('music'), row['file']), 'wb') as f: f.write(b); made['music'] += 1
        if 'tables' in only:
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, begin if begin and os.path.isfile(d('maps', begin + '.json')) else None), f, ensure_ascii=False, indent=1)
            _m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(_m))   # the card FFSeraph reads
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return dict(made)

    def midi(self, n):
        """Song ``n`` as MIDI, None for one of silence."""
        from ff3_nes_sound import midi, FRAMES
        p = self.player(n); p.run(2); return midi([(0, None, 'tempo', FRAMES * 60 / 24)] + p.events, p.ticks, (0, 1, 2)) if any(e[2] == 'on' for e in p.events) else None

    def alike(self, n): return [n]                                # maps of one drawing (Final Fantasy II)

    def drawn(self, n):
        """The reader's own picture of map ``n``, without people, as rows of RGB."""
        w, h, rgb = self.world.picture() if n == self.MAPS else self.m.picture(n, False); return [rgb[3 * w * y:3 * w * (y + 1)] for y in range(h)]

    def bag(self, many, starting, why):
        return {'bag': self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': many, 'most': 99}],
                                  "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one is this module's choice, for " + self.BAG),
                'starting_bag': self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, starting, why)}


class Builder(Famicom):
    """Final Fantasy."""
    EDITION = {'game': 'ff1', 'edition': 'nes-japan'}; TITLE = 'Final Fantasy'; RULES = ('ff1-rounds', 'ff1-levels', 'ff1-magic', 'ff1-equipment', 'ff1-battle', 'ff1-ai'); RESOURCES = ['items']; PARTY = [0, 1, 2, 3]
    TREADS = (*range(0x3A, 0x3F), 0x57)          # kinds whose feet never rest (0F:E7D0)
    MAPS, WORLD, START = 61, 256, 61; WAYS = {'down': 3, 'up': 2, 'left': 1}; BAG = 'the cartridge keeps weapons and armour with their wearers, four of each, and counts the other things'; titles = TITLES
    #: cell of a character's sheet: pose of the battle (0C:9910 to 0C:9990, named there by their moments) [HIGH; `cheers` is the pose of the arms raised]
    FIGHTS = {'waits': 0, 'strides': 1, 'strikes': 2, 'arm raised': 3, 'chants': 3, 'cheers': 3, 'kneels': 4, 'lies': 5}

    def __init__(self, rom, english=None, names=None):
        import ff1_nes, ff1_nes_media, ff1_nes_people, ff1_concord
        self.r = r = ff1_nes.Rom(rom); self.en = ff1_nes.Rom(english) if english else None; self.m = ff1_nes_media.Maps(r); self.world = ff1_nes_media.World(r); self.battle = ff1_nes_media.Battle(r); self.people = ff1_nes_people.People(r)
        self.c = ff1_concord.Concord(); self.id = 'ff1-famicom'; self.names = {}; self.icons = {k: v for k, v in ff1_nes.BOOK['pictures'].items() if k != 'E0'}; self.kinds = ff1_nes.BOOK['shop_kinds']; self.lists = {k: v['count'] for k, v in ff1_nes.BOOK['texts'].items()}
        self.fielded = self.battle.fielded(); self.dawn = None
        if names: import ff1_gba; self.dawn = ff1_gba.Rom(names)

    def number(self, n): return self.WORLD if n == self.MAPS else n                  # the world's number in the concordance; its row is the last
    def name(self, get): return {'name': words(get(self.r), self.icons), 'name_en': words(get(self.en), self.icons) if self.en else ''}

    def monster(self, i):
        """(w, h, rows) of a monster, nothing where the ground of the battle shows (the first colour of a row, which no row uses again)."""
        if i not in self.fielded: return None
        w, h, rows = self.battle.picture(*self.fielded[i]); return w, h, [[None if c & 0x3F == 0x0F else c for c in row] for row in rows]

    def looks(self): return [(look, functools.partial(lambda m, look, way, frame: self.m.figure(m, look, way, frame), m, look)) for look, (m, _kind) in sorted(self.m.looks().items())]

    def character(self, c):
        poses = self.walks(lambda way, frame: self.m.walker(c, way, frame), self.WAYS)
        for cell, pose in self.FIGHTS.items(): poses[cell] = twice(*seen(*self.battle.member(c, pose)))
        return module_pictures.sheet(poses)

    def player(self, n):
        import ff1_nes_sound
        return ff1_nes_sound.Player(ff1_nes_sound.Sound(self.r), n)

    @functools.lru_cache(None)
    def entry(self, n):
        """Where one enters a map: from the world, else by the first way of another map; a new game stands on the world (0:B010, with 7 added, 0F:CFA6)."""
        if n == self.MAPS: return self.r.b[0x3010] + 7, self.r.b[0x3011] + 7
        for get, many in ((self.world.entrance, 32), (self.m.way, 64)):
            for k in range(many):
                to = get(k)
                if to[0] == n and k in (self.entrances if many == 32 else self.ways): return to[1], to[2]
        return 32, 32

    @functools.cached_property
    def entrances(self): return {k for _x, _y, what, k in self.world.marks() if what != 'caravan'}
    @functools.cached_property
    def ways(self): return {k for n in range(self.MAPS) for _x, _y, what, k in self.m.marks(n) if what == 'way'}

    def closed(self, n, v):
        """Bit 0 of a square's first byte closes it to who walks, but for doors (kinds 02 and 04), which open when one walks into them, the second with the key (0F:CE55); a chest stops the party (0F:CDC3)."""
        if n == self.MAPS: return bool(self.world.does(v)[0] & 1)
        first = self.m.does(n, v)[0]; return bool(first & 1) and first & 0x1E not in (2, 4)

    def grid(self, n):
        if n == self.MAPS: rows, squares = self.world.rows(), [self.world.square(v) for v in range(128)]
        else: rows, squares = self.m.squares(n), [self.m.square(n, v) for v in range(128)]
        shut = [self.closed(n, v) for v in range(128)]; return [[v & 0x7F for v in row] for row in rows], squares, lambda v, _x, _y: shut[v], self.entry(n)

    def tables(self):
        r, T, table = self.r, {}, self.table; two = {'name': 'text', 'name_en': 'text', 'later': 'i32'}; row = r.row
        rows = [{**self.name(lambda g: g.said('monsters', i)), **row('monsters', i), 'later': self.later('monsters', i)} for i in range(128)]; files = self.named('monsters', [x['name_en'] for x in rows])
        for i, x in enumerate(rows): x['picture'] = files[i] + '.png'
        T['monsters'] = table('monsters', {**two, 'picture': 'text'}, rows, '0C:8520; acts: a row of the table acts, 255 none')
        T['acts'] = table('acts', {'spells': 'list:ref:spells', 'attacks': 'list:ref:spells'}, [dict(zip(('spell_chance', 'act_chance', 'spells', 'attacks'), r.acts(i))) for i in range(44)], '0C:9020: chances of 128, spells in turn, attacks in turn (rows of spells from 66 on)')
        gear = {t: {k: 0 for k in row(t, 0)} for t in ('weapons', 'armour')}; rows = []
        for i in range(108):
            of = ('weapons', i - 28) if 28 <= i < 68 else ('armour', i - 68) if i >= 68 else None; x = {**gear['weapons'], **gear['armour'], **(row(*of) if of else {})}
            rows.append({**self.name(lambda g: g.name(i) if i and not 18 <= i < 22 else ''), 'kind': 3 if 28 <= i < 68 else 4 if i >= 68 else 2 if i >= 22 else 1 if 1 <= i < 18 else 0, 'price': r.price(i), **x, 'worn_by': r.usable(*of) if of else [], 'later': self.later('items', i)})
        T['items'] = table('items', {**two, 'worn_by': 'list:ref:classes'}, rows, 'by the list of names (0A:B700): kind 1 of the story (1 to 17), 2 things (22 to 27), 3 weapons (28 to 67, 0C:8000), 4 armour (68 to 107, 0C:8140), 0 no thing; price 0D:BC00; worn_by 0E:BF50, 0E:BFA0; casts: a spell and 1')
        spell = lambda i: self.name(lambda g: g.spell(i)); act = lambda i: {**row('spells', i), 'message': row('messages', i)['message'] if i < 64 else 0}
        T['magic'] = table('magic', {**two, 'learnt_by': 'list:ref:classes'}, [{**spell(i), 'level': i // 8 + 1, 'black': i >> 2 & 1, 'price': r.price(176 + i), 'learnt_by': r.learnable(i), **act(i), 'later': self.later('magic', i)} for i in range(64)], 'the 64 spells one buys, eight a level, white first: 0C:81E0, 0D:BC00, 0E:AD13')
        T['spells'] = table('spells', {'name': 'text', 'name_en': 'text'}, [{**spell(i), **act(i)} for i in range(92)], '0C:81E0: the 64 spells, two potions in battle (64, 65), what monsters do (66 to 91); message: what is said when it works (0C:84C0)')
        T['attacks'] = table('attacks', two, [{**self.name(lambda g: g.said('attacks', i)), 'spell': 66 + i, 'later': self.later('attacks', i)} for i in range(26)], '0A:B600: what monsters do, by the rows of spells')
        start = {k: v for k, v in row('classes', 0).items() if k != 'class' and not k.startswith('unused')}; add = lambda name, c: r.b[int(self.grown[name], 16) + c]
        rows = [{**self.name(lambda g: g.name(240 + c)), 'figure': c, 'risen': c + 6 if c < 6 else c, **({k: row('classes', c)[k] for k in start} if c < 6 else dict.fromkeys(start, 0)), 'level_adds_hit': add('hit', c), 'level_adds_magic_defence': add('magic_defence', c), 'later': self.later('characters', c)} for c in range(12)]
        T['classes'] = table('classes', {**two, 'figure': 'ref:figures', 'risen': 'ref:classes'}, rows, 'names from F0 on; how a class begins 00:B040 (zeros for the six that only the class change gives: risen, 0E:95AE); what each level adds 0B:9DDC, 0B:9DE8')
        T['levels'] = table('levels', {}, [{'level': i + 2, 'experience': row('experience', i)['total']} for i in range(49)], '0B:9000: experience in all')
        T['growth'] = table('growth', {}, [{'class': i // 49, 'level': i % 49 + 2, **row('growth', i)} for i in range(294)], '0B:9094: what rises for certain, bit by bit, and the levels of magic that gain a charge; a class and its risen form share the rows')
        rows = []
        for i in range(256):
            f, who = row('formations', i & 127), r.formation(i); rows.append({'monsters': [m for m, _a, b in who if b], 'least': [a for _m, a, b in who if b], 'most': [b for _m, _a, b in who if b], 'field': f['kind_and_tiles'] >> 4, 'surprise': f['surprise'], 'no_flight': f['flags'] & 1, 'later': self.later('formations', i)})
        T['formations'] = table('formations', {'monsters': 'list:ref:monsters', 'least': 'list:u8', 'most': 'list:u8', 'later': 'i32'}, rows, '0B:8400; from 128 on the second numbers of the battle 128 lower; field: 0 nine small ones, 1 four large, 2 both, 3 a fiend, 4 the last')
        T['encounters'] = table('encounters', {'formations': 'list:ref:formations'}, [{'formations': list(row('encounters', i).values())} for i in range(128)], '0B:8000: eight formations of a place, drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64; 0 to 63 the fields of the world, eight by eight of 32 squares; 64 and 65 its rivers, 66 the sea; from 64 on also the maps')
        # maps
        marks = {n: self.m.marks(n) for n in range(self.MAPS)}; taken = set(); rows = []; sets = [self.m.tiles(n) for n in range(self.MAPS)]
        for n in range(self.MAPS + 1):
            here = n == self.MAPS; x, y = self.entry(n); p = self.place(self.number(n))
            rows.append({'name': '', 'title': p, 'place': p, 'map': 'world' if here else slug('%s %d' % (p or 'unnamed', n), n, taken), 'song': 4 if here else r.b[0x3CFC5 + sets[n]] & 0x3F, 'x': x, 'y': y, 'squares': 0 if here else sets[n], 'encounters': 0 if here else 64 + n, 'rate': row('rates', 0 if here else n + 1)['below'],
                         'later': self.later('maps', self.number(n))})
        T['maps'] = table('maps', {'name': 'text', 'title': 'text', 'place': 'text', 'map': 'text', 'later': 'i32'}, rows, 'maps 0 to 60 and, as row 61, the world; map: its file; the game shows no names of places: place and title are that of Dawn of Souls, by the concordance; x, y: where one enters, on the world where a new game begins (00:B010 and 7); '
                               'song 0F:CFC5 by the set of squares; a battle at a step when the number drawn (of 256) is below rate (0B:8C00); encounters: its row, on the world the first of 64')
        P, X, C, E = [], [], [], []; W = self.MAPS; talk = module_people.Talk(); says = [talk.of([('', self.said(k))]) for k in range(208)]
        for n in range(self.MAPS):
            grid = self.m.squares(n); back = {v for v in range(128) if self.m.does(n, v)[0] & 0xC0 == 0x40}; shut = {v for v in range(128) if self.closed(n, v)}
            for k, x, y, room, still, there in self.m.people(n): P.append({'map': n, 'person': k, 'x': x, 'y': y, 'in_room': int(room), 'moves': int(not still), 'treads': int(still or k in self.TREADS), 'pace': 12, 'pause': 34, 'there': int(there), 'look': self.m.look(k), 'figure': None, 'says': says[k]})
            for x, y, what, number in marks[n]:
                if what == 'way': to, tx, ty, room = self.m.way(number); X.append({'map': n, 'x': x, 'y': y, 'kind': 0, 'to_map': to, 'to_x': tx, 'to_y': ty, 'in_room': int(room)})
                elif what == 'world': tx, ty = self.world.way(number); X.append({'map': n, 'x': x, 'y': y, 'kind': 1, 'to_map': W, 'to_x': tx, 'to_y': ty, 'in_room': 0})
                elif what == 'back':                               # only those that can be stepped on from a square that is not one of them
                    if grid[y][x] & 127 not in shut and any(0 <= i < 64 and 0 <= j < 64 and grid[j][i] & 127 not in back | shut for i, j in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))): X.append({'map': n, 'x': x, 'y': y, 'kind': 2, 'to_map': -1, 'to_x': 0, 'to_y': 0, 'in_room': 0})
                elif what == 'chest': v = row('chests', number)['thing']; gil = 108 <= v < 176; C.append({'map': n, 'x': x, 'y': y, 'mark': number, 'number': -1 if gil else v, 'gil': r.price(v) if gil else 0, 'later': self.later('chests', number)})
                else: E.append({'map': n, 'x': x, 'y': y, 'what': what, 'number': -1 if number is None else number})
        for x, y, what, number in self.world.marks():
            if what == 'caravan': E.append({'map': W, 'x': x, 'y': y, 'what': what, 'number': number}); continue
            to, tx, ty = self.world.entrance(number); X.append({'map': W, 'x': x, 'y': y, 'kind': 3 if what == 'chime' else 0, 'to_map': to, 'to_x': tx, 'to_y': ty, 'in_room': 0})
        for x in X: x.update(way=(0, 2, 1, 0)[x['kind']], there=int(x['kind'] != 3))
        T['talk'] = table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what each kind of person says in a new game (0E:902B, tools/ff1_nes_people.py), in English where the American cartridge is there')
        T['people'] = table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P), 'person': 'ref:persons'}, P, '00:B400, fifteen a map, in the columns every module shares (format.md, "People and chests"): kind of person, square, in a room; there: in a new game; look: figures/unnamed-LOOK.png; how they walk: 0F:E599 to 0F:E764')
        T['exits'] = table('exits', {'map': 'ref:maps', 'to_map': 'i32'}, X, 'kind 0 a way into a map (00:AD00; from the world 00:AC00), 1 out to the world (00:AC60), 2 back to where one came from (to_map -1; only the squares one reaches first: around the towns all land is such), 3 from the world with the chime only; ' + module_ways.SAYS)
        T['chests'] = table('chests', {**module_people.kinds(module_people.CHEST_COLUMNS, C), 'later': 'i32'}, C, '00:B100, in the columns every module shares; mark: the number of the chest, by which the game remembers it; an opened one looks as before')
        T['events'] = table('events', {'map': 'ref:maps', 'what': 'text', 'number': 'i32'}, E, 'other squares that do something (0F:CDA3): shop (its number), locked (needs the key), battle (a formation), crystal (0 to 3), crown and cube (needed to pass), says (a line, looked at), caravan (a shop)')
        # who and what is told
        routines = sorted({self.people.routine(k) for k in range(208)}); f = int(self.flags, 16)
        T['persons'] = table('persons', {'says': 'list:u8', 'does': 'text', 'later': 'text'}, [{'routine': routines.index(self.people.routine(k)), 'bytes': list(self.people.row(k)), 'look': self.m.look(k), 'there': r.b[f + k] & 1, 'says': sorted({line for _c, line, _e in self.people.rules(k) if line is not None}),
                               'does': '\n'.join(self.people.words(k)), 'later': self.later('events', k, True)} for k in range(208)], 'the 208 kinds of person: one of 42 routines (0E:90D3), its four bytes (0E:95D5), the lines it says, and in words what it asks and does; later: the scripts of the later versions that do the same')
        shops = []; where = collections.defaultdict(set)
        for x in E: where[x['number']].update({x['map']} if x['what'] in ('shop', 'caravan') else ())
        for n in range(71):
            what, goods, price = r.shop(n); magic = what in (2, 3); shops.append({'kind': what, 'goods': [g - 176 for g in goods] if magic else goods, 'price': price or 0, 'maps': sorted(where[n]), 'later': self.later('shops', n)})
        T['shops'] = table('shops', {'goods': 'list:u8', 'maps': 'list:ref:maps', 'later': 'i32'}, shops, '0E:8300; kind ' + ', '.join('%s %s' % kv for kv in self.kinds.items()) + '; goods: items, of kinds 2 and 3 rows of magic; price: of a clinic or an inn; maps: where its door is')
        T['texts'] = table('texts', {'list': 'text', 'ja': 'text', 'en': 'text', 'later': 'i32'}, [{'list': k, 'number': i, 'ja': r.said(k, i), 'en': self.en.said(k, i) if self.en else '', 'later': self.later('messages', i) if k == 'lines' else -1} for k, many in self.lists.items() for i in range(many)],
                           'the lists of data/ff1_nes.json by number: story, lines (what people and squares say), names, monsters, attacks, battle, menus, shops; en: the American cartridge; signs of the game stand as <hex>, a new line as /')
        T['songs'] = self.songs(range(1, 25), 'the 24 songs of 0D:8000')
        fig = self.named('figures', [x['name_en'] or 'class %d' % c for c, x in enumerate(T['classes']['rows'])])
        self.figured(T, fig, 'the twelve classes: on the map 02:9000 (the party is drawn as its first member, 0F:E9BF), in battle 09:9000; sheets as Dimensions lays its own out (tools/module_pictures.py), each dot doubled')
        T['characters'] = table('characters', {'name': 'text', 'figure': 'ref:figures', 'class': 'ref:classes'}, [{'name': T['classes']['rows'][c]['name_en'] or T['classes']['rows'][c]['name'], 'figure': c, 'class': c} for c in range(4)], 'the four places of a new party with the classes its screen begins with (0E:A0C7); the player names them: until then they carry their class\'s name')
        b = r.b; T['start'] = table('start', {}, [{'gil': int.from_bytes(b[0x301C:0x301F], 'little'), 'x': b[0x3010] + 7, 'y': b[0x3011] + 7, 'memory': list(b[0x3000:0x3100])}], 'a new game: 00:B000 to 6000; the purse at 601C, the place on the world at 6010 (and 7); memory: the 256 bytes as they are')
        T.update(self.bag(108, [{'slot': k, 'number': n, 'count': b[0x3020 + n]} for k, n in enumerate(n for n in range(28) if b[0x3020 + n])], 'a new game carries nothing: the counts at 00:B020 are all 0')); return T

    def said(self, kind):
        """What a kind of person says when a new game's first question is theirs."""
        import ff1_nes_people
        b = self.r.b; mem = bytearray(0x10000); mem[0x6000:0x6100] = b[0x3000:0x3100]; mem[0x6200:0x6300] = b[0x2F00:0x3000]; line = ff1_nes_people.Model(self.r).speak(kind, mem, 0)
        return '' if line is None else plain_line((self.en or self.r).said('lines', line))

    @property
    def grown(self): import ff1_nes; return ff1_nes.BOOK['values']['growth_by_class']
    @property
    def flags(self): import ff1_nes; return ff1_nes.BOOK['values']['start']['flags']


def walls_of(out, tables):
    walls = {}
    for n, row in enumerate(tables['maps']['rows']):
        with open(os.path.join(out, 'maps', row['map'] + '.json'), encoding='utf-8') as f: walls[n] = json.load(f)['walls']
    return walls


def judged(b, out, tables, made):
    """What both games are asked: the format, the packed twin, the figures; and of the walls what they were not made from: whom one can speak to, and which exits one reaches on foot."""
    import module_check
    with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
    walls = walls_of(out, tables); free = lambda n, x, y: 0 <= y < len(walls[n]) and 0 <= x < len(walls[n][0]) and walls[n][y][x] == '.'
    begins = collections.defaultdict(set); rows = tables['maps']['rows']
    for n, row in enumerate(rows): begins[n].add((row['x'], row['y']))
    for x in tables['exits']['rows']:
        if x['to_map'] >= 0: begins[x['to_map']].add((x['to_x'], x['to_y']))
    reached = {}
    for n in walls:
        seen, todo = set(), [p for p in begins[n]] if len(walls[n]) < 200 else []
        while todo:
            x, y = todo.pop()
            if b.ROUND: x %= len(walls[n][0]); y %= len(walls[n])      # the game's maps go round: who leaves at one side comes in at the other
            if (x, y) in seen or not free(n, x, y): continue
            seen.add((x, y)); todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        reached[n] = seen
    near = {n: set().union(*(reached[k] for k in b.alike(n))) if n < b.MAPS else set() for n in walls}
    exits = [x for x in tables['exits']['rows'] if len(walls[x['map']]) < 200]; got = sum((x['x'], x['y']) in near[x['map']] for x in exits); land = [x for x in tables['exits']['rows'] if x['to_map'] >= 0]; stand = sum(free(x['to_map'], x['to_x'], x['to_y']) for x in land)
    beside = lambda x, far: any((x['x'] + k * dx, x['y'] + k * dy) in near[x['map']] for k in far for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    chests = {x['mark']: False for x in tables['chests']['rows']}; chests.update({x['mark']: True for x in tables['chests']['rows'] if beside(x, (1,))}); open_ = sum(chests.values()); seen = [x for x in tables['people']['rows'] if x['look'] not in b.UNSEEN]; talk = [sum(beside(x, (0, 1, 2)) for x in seen), len(seen)]
    drawn = [module_pictures.redrawn(out, b.drawn, every) for every in b.EVERY]; good, tried, worst = sum(x[0] for x in drawn), sum(x[1] for x in drawn), min(x[2] for x in drawn); sheets = module_pictures.judged(out, len(b.names['figures'])); files = [y for x in ('monsters', 'figures') for y in b.names[x]]
    return [('the checker of the format reads the module and finds nothing wrong; the card FFSeraph reads is written', os.path.isfile(os.path.join(out, 'ffseraph-game.txt')), made),
            ('the packed tables read back the same', module_check.same(tables, module_check.read(packed)) is True, len(packed)),
            ('file names are the game\'s own, each once', all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in files) and len(set(b.names['monsters'])) == 128, len(set(files))),
            ('maps drawn from the module\'s own files are the reader\'s pictures, dot for dot', good == tried and worst == 1, (good, tried, worst)),
            ('the walls, by what they were not made from: people one can speak to, exits one reaches from where one enters, squares one is put on that are free, chests one reaches', talk[0] >= 0.94 * talk[1] and got >= 0.97 * len(exits) and stand >= len(land) - 1 and open_ >= 0.97 * len(chests) and not any(free(x['map'], x['x'], x['y']) for x in tables['chests']['rows']),
             {'people': talk, 'exits': [got, len(exits)], 'put on': [stand, len(land)], 'chests by number': [open_, len(chests)], 'closed': round(made['squares closed'] / made['squares'], 3), 'entries moved': made.get('entries moved', 0)}),
            ('the sheets of the members are laid out as Dimensions\' own, every cell of walk and battle filled, and nobody stands in a stride', sheets['sheets'] == sheets["laid out as Dimensions'"] == sheets['with every cell of walk and battle'] and sheets['feet further apart in the step to the side'] >= sheets['sheets'] - b.CLOAKS, sheets)]


Builder.UNSEEN, Builder.CLOAKS, Builder.ROUND, Builder.EVERY = (), 3, True, (12, 61)                         # who wears a cloak to the ground shows no feet


def check(rom, english=None, names=None):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom, english, names); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out); T = {k: len(t['rows']) for k, t in tables.items()}; say = judged(b, out, tables, made)
        later = {k: sum(1 for row in tables[k]['rows'] if row['later'] not in (-1, '')) for k in ('monsters', 'items', 'magic', 'attacks', 'classes', 'formations', 'maps', 'chests', 'shops', 'persons', 'songs')}
    return say + [('rows of the tables', (T['monsters'], T['items'], T['magic'], T['spells'], T['classes'], T['levels'], T['growth'], T['formations'], T['maps'], T['persons'], T['shops'], T['songs'], T['figures'], T['characters'], T['starting_bag']) == (128, 108, 64, 92, 12, 49, 294, 256, 62, 208, 71, 24, 41, 4, 0), T),
                  ('rows that name their number in the later versions, as the concordance has them', (later['monsters'], later['items'], later['magic'], later['attacks'], later['maps'], later['shops']) == (128, 103, 64, 26, 62, 52) and later['persons'] == 178, later)]


def find(root, game, folder, patterns):
    for p in patterns:
        hits = sorted(glob.glob(os.path.join(root, 'Analysis', game, folder, p)))
        if hits: return hits[0]


def run(B, check, plan, doc, places):
    """The command line of both games. `places`: {option: (folder of Analysis/GAME, patterns, help)}."""
    game = B.EDITION['game']; ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--root')
    for k, (_folder, _patterns, text) in places.items(): ap.add_argument('--' + k, help=text)
    ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS)); ap.add_argument('--modules', help='instead of --out: the folder that holds your modules (such as FFSeraph-modules-test/modules); the module is written into its own folder there')
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.modules and not a.out: a.out = os.path.join(a.modules, game + '-famicom')
    if a.plan: print(plan); return 0
    files = [getattr(a, k) or next((h for g in dict.fromkeys((game, 'ff1')) for h in [find(a.root, g, folder, patterns) if a.root else None] if h), None) for k, (folder, patterns, _t) in places.items()]
    if not files[0]: ap.error('the Japanese cartridge is needed: --nes or --root')
    if a.check:
        bad = 0
        for what, ok, said in check(*files): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/%s-famicom or --modules DIR/modules is needed (outside every repository), or --plan, or --check' % game)
    full = os.path.abspath(a.out); p = full
    while p != os.path.dirname(p):
        if os.path.isdir(os.path.join(p, '.git')): ap.error('--out lies inside a repository (%s): a module is the owner\'s game and is built outside every repository' % p)
        p = os.path.dirname(p)
    made = B(*files).write(full, tuple(x for x in a.only.split(',') if x))
    for k, v in made.items(): print('%-16s %s' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out)); return 0


PLACES = {'nes': ('nes', ('*Japan*Rev 0A*.nes', '*(Japan).nes'), 'the Japanese Famicom cartridge, Rev 0A (.nes)'), 'english': ('nes', ('Final Fantasy (U*.nes',), 'the American cartridge, for the English names and texts'),
          'names': ('gba', ('*.gba',), 'Dawn of Souls (.gba), for the names of the places')}

if __name__ == '__main__': sys.exit(run(Builder, check, PLAN, __doc__, PLACES))
