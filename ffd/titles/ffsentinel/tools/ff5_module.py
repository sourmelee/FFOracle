#!/usr/bin/env python3
"""Final Fantasy V as a game module of FFSeraph (format module/1, docs/modules/format.md), built locally from the owner's own files.

  python3 -B tools/ff5_module.py --plan                                         # what the recipe takes from where
  python3 -B tools/ff5_module.py --root ROOT --check                            # build the tables and maps into a folder of their own, check them, throw them away
  python3 -B tools/ff5_module.py --root ROOT --out DIR/modules/ff5-advance      # the module as on Advance
  python3 -B tools/ff5_module.py --root ROOT --look android --out DIR/modules/ff5-android   # the module of Android, from Android alone (tools/ff5_android_module.py)
  ... --only tables,maps                                                        # some kinds only: tables, monsters, faces, figures, backdrops, tilesets, maps, music

ROOT holds `Analysis/ff5/gba/*.gba` (and, for the Android look, `Analysis/ff5/android/extracted_obb/ffv/raw`); or --gba ROM, --android FOLDER.
The numbers are Advance's: its tables carry the cartridge's rows (docs/games/ff5-concord.md), so every table has a column `lead`, the row's number in
the Japanese cartridge. Why two looks, and which fits FFSeraph better: docs/games/ff5-module.md. The module is the owner's game: it is written outside
every repository and never given on. Read-only on the inputs; standard library only.
"""
import argparse, glob, json, os, re, struct, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff4_module import slug, kind, plain
import ff5_people, ff5_worlds, module_people, module_pictures, module_ways
#: cell of a character's sheet: picture of the field sprite (two a way; 5, 6 an arm up, 12 the head bowed, 15 lying) and pose of the figure in battle, by sight beside Dimensions' own sheet,
#: whose twelve cells these twelve poses are [MEDIUM; Android's sheets of the same poses have the same numbers in its btlanm_sp.dat]
FIELD = {'down': 0, 'down step': 1, 'left': 2, 'left step': 3, 'up': 4, 'waves': 6, 'waves wide': 5, 'eyes shut': 12, 'fallen forward': 15}
FIGHTS = {'waits': 0, 'guards': 1, 'strides': 2, 'kneels': 3, 'walks on': 4, 'strikes': 5, 'arm raised': 6, 'cheers': 7, 'is hit': 8, 'chants': 9, 'chants on': 10, 'lies': 11}

EDITION = {'game': 'ff5', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'backdrops', 'tilesets', 'maps', 'music')
START = 32                                                    # the map a test begins on: the town of Tule
#: our words for the five (the first is named by the player; the game writes the others as speakers of its texts)
MEMBERS = ('bartz', 'lenna', 'galuf', 'faris', 'krile')
RULESET = {'name': 'ff5', 'party': {'active': 4, 'reserve': 1, 'parties': 1}, 'turns': 'ff5-atb', 'growth': ['ff5-levels'], 'abilities': ['ff5-jobs'],
           'resources': ['mp', 'items'], 'equipment': 'ff5-equipment', 'battle': 'ff5-battle', 'monsters': 'ff5-ai',
           'menus': ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
PLAN = """The recipe of the modules `ff5-advance` and `ff5-android` (source of every table: Final Fantasy V Advance, USA; rows keep the game's numbers)

  tables/monsters      monsters, steal_drop, control, special_attack of schemas/ff5_snes_gba.json, side by side; `number`: Advance's own number
                       (rows 288 on are its 512 on, the bosses); `lead`: the number in the Japanese cartridge
  tables/items         every item in the game's one count: its name, its kind (0 weapon, 1 armour, 2 thing to use) and its row there
  tables/weapons, armour, consumables, magic, jobs, formations, shops, levels      the game's tables, column for column
  tables/characters    the five, each with a face and a walking figure;  tables/figures: how their sheets are laid out
  tables/maps          the 547 maps: the place as the game writes it, the file in maps/, the cartridge's map
  tables/texts         the texts as the scripts number them, with the cartridge's dialogue where one is paired
  tables/songs         the 72 songs of the cartridge's numbers
  maps/, tilesets/     Advance look: every half of a map's planes in the game's order, plane 3 and colour mixing too, on sheets of its own squares, each dot doubled.
                       The module of Android (--look android) is built from Android alone: its own tables and numbers, its maps as they are with
                       walls, its pictures, songs as Ogg and twelve languages (docs/games/ff5-module.md)
  monsters/, faces/, figures/, backdrops/, music/     Advance's pictures and the songs as MIDI

  tables/people, talk, chests, exits     who stands on each map in a new game and what they say, what the chests hold, where the doors lead (tools/ff5_people.py); the walls of the
                       maps are the game's own, side by side

Not in the module of Advance yet: scenes; the worlds; songs with sound."""


class Builder:
    def __init__(self, rom):
        import ff5_gba_media, ff5_script, ff5_concord
        self.r = ff5_gba_media.Advance(rom); self.s = ff5_script.Script(self.r); self.c = ff5_concord.Concord(); self.who = ff5_people.Dwellers(self.r); self.worlds = ff5_worlds.Worlds(self.r); self.opened = {}
        self.id = 'ff5-advance'; self.names = {}
        self.source = lambda where: {**EDITION, 'from': where}

    def lead(self, what, n):
        v = self.c.back(what, n, 'gba-usa'); return -1 if v is None else v

    def table(self, name, columns, rows, where):
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k not in kinds: kinds[k] = kind([row[k] for row in rows])
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    def fields(self, name, i):
        """A row of a table of the schema as {column: number or list}; what Advance does not store is left out."""
        raw = self.r.row(name, i); out = {}
        for f in self.r.tables[name]['fields']:
            n = f.get('count'); w = f['width'] // n if n else f['width']; part = raw[f['at']:f['at'] + f['width']]
            if None in part or len(part) < f['width']: continue
            vals = [int.from_bytes(bytes(part[k * w:(k + 1) * w]), 'little') for k in range(n or 1)]
            out[plain(f['key'])] = vals if n else vals[0]
        return out

    def whole(self, rows):
        """Only the columns every row has."""
        keep = set.intersection(*[set(r) for r in rows]) if rows else set(); return [{k: v for k, v in r.items() if k in keep} for r in rows]

    def monster_ids(self):
        n = self.r.table('monsters')[2]; return list(range(n)) + list(range(512, 512 + 214))      # 288 and the 214 bosses: 502 rows, the count of Android's list less its empty first

    def named(self, what, titles):
        if what not in self.names: taken = set(); self.names[what] = [slug(t, i, taken) for i, t in enumerate(titles)]
        return self.names[what]

    def tables(self):
        r = self.r; T = {}; lists = lambda rows: {k: 'list:' + kind([x for row in rows for x in row[k]]) for k in rows[0] if isinstance(rows[0][k], list)}
        ids = self.monster_ids(); row_of = {m: i for i, m in enumerate(ids)}; titles = [r.monster_name(m) for m in ids]; files = self.named('monsters', titles); rows = []
        for i, m in enumerate(ids):
            row = {'name': titles[i], 'picture': files[i] + '.png', 'number': m, **self.fields('monsters', m)}
            if m < r.table('steal_drop')[2]:
                for part in ('steal_drop', 'control', 'special_attack'): row.update(self.fields(part, m))
            row['lead'] = self.lead('monsters', m); rows.append(row)
        rows = self.whole(rows); T['monsters'] = self.table('monsters', {'name': 'text', 'picture': 'text', **lists(rows)}, rows, 'monsters of schemas/ff5_snes_gba.json (steal_drop, control, special_attack only where every row has them)')
        names = r.names('items'); items = []
        for part, what in (('weapons', 0), ('armour', 1), ('consumables', 2)):
            n = r.table(part)[2]; rows = self.whole([self.fields(part, i) for i in range(n)]); T[part] = self.table(part, lists(rows), rows, part)
            for i in range(n): k = len(items); items.append({'name': names[k] if k < len(names) else '', 'kind': what, 'row': i, 'lead': self.lead('items', k)})
        T['items'] = self.table('items', {'name': 'text'}, items, 'the names of the items; kind 0: a row of weapons, 1: of armour, 2: of consumables')
        names = r.names('spells'); rows = self.whole([{'name': names[i] if i < len(names) else '', **self.fields('magic', i), 'lead': self.lead('magic', i)} for i in range(r.table('magic')[2])])
        T['magic'] = self.table('magic', {'name': 'text', **lists(rows)}, rows, 'magic')
        names = r.names('jobs'); rows = []
        for i in range(r.table('job_stats')[2]):
            row = {'name': names[i] if i < len(names) else ''}
            for part in ('job_stats', 'job_equipment', 'job_commands', 'job_innate'): row.update(self.fields(part, i))
            row['lead'] = self.lead('jobs', i); rows.append(row)
        rows = self.whole(rows); T['jobs'] = self.table('jobs', {'name': 'text'}, rows, 'job_stats, job_equipment, job_commands, job_innate')
        at, size, n = r.table('formations'); rows = []
        for i in range(n):
            row = self.fields('formations', i); row.pop('enemies', None); mine = [r.u(at + size * i + 4 + 2 * k) for k in range(8)]     # the eight numbers are 16 bits wide in Advance
            row['monsters'] = [row_of[m] for m in mine if m in row_of]; row['slots'] = [k for k, m in enumerate(mine) if m in row_of]; row['lead'] = self.lead('formations', i); rows.append(row)
        rows = self.whole(rows); T['formations'] = self.table('formations', {'monsters': 'list:ref:monsters', 'slots': 'list:u8'}, rows, 'formations; monsters: rows of the table monsters, slots: the place of each among the eight')
        rows = []
        for i in range(r.table('shops')[2]): row = r.row('shops', i); rows.append({'kind': row[0], 'goods': [g for g in row[1:9] if g], 'lead': self.lead('shops', i)})
        T['shops'] = self.table('shops', {'goods': 'list:u16'}, rows, 'shops; goods: items, or magic where the kind\'s low bits are 0')
        people = list(MEMBERS)
        T['figures'] = self.table('figures', *module_pictures.table(people),
                                  'the five, each a sheet as Dimensions lays its own out (tools/module_pictures.py): field sprites 0x4D to 0x51 and the Freelancer in battle, each dot doubled')
        T['characters'] = self.table('characters', {'name': 'text', 'face': 'text', 'figure': 'ref:figures'}, [{'name': n.capitalize(), 'face': n + '.png', 'figure': i} for i, n in enumerate(people)],
                                     'the five; no table of the game lists them: the names are the recipe\'s')
        places = r.names('places'); taken = set(); rows = []
        for m in range(r.MAPS):
            place = places[m] if m < len(places) else ''
            rows.append({'name': place, 'map': slug('%s %d' % (place or 'unnamed', m), m, taken) if self.has_map(m) or m in self.worlds.WALKED else '', 'song': r.header(m)[25], 'lead': self.lead('maps', m)})
        T['maps'] = self.table('maps', {'name': 'text', 'map': 'text'}, rows, 'the maps of Advance; name: the place as the game writes it; map: its file in maps/, empty where none is built (the sea floors, where nobody walks, and maps without a tilemap); song: byte 25 of its header')
        rows = []
        for i in range(len(r.strings())):
            try: en = r.text(i)
            except Exception: en = ''
            rows.append({'en': en, 'lead': self.lead('messages', i)})
        T['texts'] = self.table('texts', {'en': 'text'}, rows, 'the texts as Advance numbers them; signs of the game stand as <hex>')
        P, talk, C, X, self.drawn = self.who.tables([m for m, x in enumerate(T['maps']['rows']) if x['map'] and m not in self.worlds.WALKED], len(people), self.worlds)
        T['figures']['rows'] += [{'name': name, 'walk': walk, 'ticks': ticks} for name, _sheet, walk, ticks in self.drawn]
        T['people'] = self.table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P), 'keeps': 'list:u16'}, P, 'the people of each map in a new game (tools/ff5_people.py) in the columns every module shares; list, sprite, movement and look are the game\'s own')
        T['talk'] = self.table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what people say in a new game, page by page: their events, followed with every flag at 0 up to a scene, a question, a shop or a fight')
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32', 'to_number': 'i32'}, X, 'the doors of each map, the ways from the worlds into them, and the squares that lead back to the world (way 1); to_number: the map as the game writes it, -1 for a way back; to_map: its row; ' + module_ways.SAYS)
        T['chests'] = self.table('chests', module_people.kinds(module_people.CHEST_COLUMNS, C), C, 'the chests of each map in the columns every module shares; mark: the number of the chest, by which the game remembers it (09D4); magic: a spell it teaches, battle: the fight that guards it (event_battles), -1 none')
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': '', 'file': 'unnamed-%d.mid' % i, 'lead': i} for i in range(72)], 'the 72 songs that have the cartridge\'s numbers; the game writes no titles')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': len(T['items']['rows']), 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [],
                                       "a new game's bag is not read for this game: no row is written, which does not say that the bag is empty")
        return T

    # ---- maps
    def planes(self, m):
        """[(tiles of a plane, 64 x 64)] of a map of Advance, the plane behind first; [] where it has none."""
        if m < 5: return []
        h = self.r.header(m); v = int.from_bytes(h[12:16], 'little'); out = []
        for l in (1, 0):
            i = (v >> 10 * l & 0x3FF) - 1
            if not 0 <= i < 380: continue
            try: t = self.r.layer(i)
            except Exception: continue
            if len(t) == 4096 and (l == 0 or len(set(t)) > 1): out.append(t)
        return out

    def has_map(self, m): return bool(self.planes(m))

    def composed(self, m):
        """(layers, squares) of a map of 64 x 64 squares as the cartridge shows it (module_pictures.planes): the halves of its three planes, mixed by the arithmetic of its header.
        The squares of its opened chests come last; self.opened says which: {(map, x, y): number}."""
        import ff5_gba_media as G
        r = self.r; h = r.header(m); T4, T2 = r.map_tiles(h); s = h[8] & 63; ts = r.tilemap(r.ptr(G.T_SET, s))[2]; pr = r.b[G.PRIORITY + 1024 * s:G.PRIORITY + 1024 * s + 1024]
        maths, main, sub = r.b[G.LAYERS + 3 * (h[4] & 63):][:3]; main |= 1; v = int.from_bytes(h[12:16], 'little'); tile = {}; halves = {}; blank = [bytes(8)] * 8
        for l in range(3):
            i = (v >> 10 * l & 0x3FF) - 1
            if not (main | sub) >> l & 1 or not 0 <= i < 380: continue
            try: t = r.layer(i)
            except Exception: continue
            if len(t) != 4096: continue
            tile[l] = list(t); T = T2 if l == 2 else T4
            for t in {*tile[l], *((ff5_people.OPEN,) if l == 0 else ())}:
                corners = []
                for q in range(4):
                    n = (t // 16 * 2 + (q >> 1)) * 32 + t % 16 * 2 + (q & 1); e = ts[n]
                    corners.append((T[e & 0x3FF] if e & 0x3FF < len(T) else blank, (e >> 12) * (4 if l == 2 else 16), e >> 10 & 1, e >> 11 & 1, pr[n] & 1))
                halves[l, t] = module_pictures.halves(corners)
        pal = r.palette(r.ptr(G.T_PAL, h[0x16])); layers, squares = module_pictures.planes(64, 64, tile, halves, pal, maths, main, sub)
        chests = [(c['x'], c['y']) for c in self.s.objects(m)['chests'] if 0 in tile and tile[0][c['y'] * 64 + c['x']] == ff5_people.SHUT]
        if chests:                                                                 # the same squares with the tile the game puts there, everything under the figures in one
            other, drawn = module_pictures.planes(len(chests), 1, {l: [ff5_people.OPEN if l == 0 else t[y * 64 + x] for x, y in chests] for l, t in tile.items()}, halves, pal, maths, main, sub); known = {}
            for k, (x, y) in enumerate(chests):
                rows = [bytes(128)] * 16
                for one in other:
                    n = one['tiles'][0][k]
                    if one['under'] and n: rows = [module_pictures.over(a, b) for a, b in zip(rows, drawn[n - 1])]
                whole = b''.join(rows)
                if whole not in known: squares.append(rows); known[whole] = len(squares)
                self.opened[m, x, y] = known[whole]
        return layers, squares

    def picture(self, m):
        """The reader's own picture of map `m`, rows of RGB."""
        if m not in self.worlds.WALKED: return self.r.map_image(m)
        rows, pal = self.r.world_image(m); pal = (list(pal) + [(0, 0, 0)] * 256)[:256]; return [b''.join(bytes(pal[c]) for c in r) for r in rows]

    def map_advance(self, m, name, tilesets):
        """The map as a map of a module: its squares on sheets of its own (NAME-1, NAME-2), a square of the game a tile here."""
        walls = (self.who.walls(m) or (['.' * 64] * 64,))[0]; layers, squares = self.composed(m)
        return {'map': name, 'size': [64, 64], 'dots': 32, 'sheets': module_pictures.tilesets(tilesets, name, squares), 'layers': layers,
                'walls': walls, 'start': dict(zip(('y', 'x'), min((abs(x - 32) + abs(y - 32), y, x) for y in range(64) for x in range(64) if walls[y][x] != '#')[1:]), facing='down')}

    def character(self, who, job=None):
        """The sheet of a member (module_pictures.py), as the Freelancer or in a job: field sprite 0x4D + who and the twelve poses of the figure in battle, each dot doubled.
        The field sprite has two pictures a way; looking up it steps by its one picture turned round, as the game does. Its poses of events come below."""
        r = self.r; c = r.npc(0x4D + who); pal = list(r.npc_palette(0x4D + who)) + [(0, 0, 0)] * 256
        field = lambda k, mirror=False: module_pictures.doubled([bytes(row[k * 16:k * 16 + 16]) for row in c.rows[:16]], pal, mirror)
        more = [module_pictures.doubled([bytes(row[k * 16:k * 16 + 16]) for row in c.rows[16:32]], pal) for k in range(c.w // 16)] if c.h >= 32 else []
        walk = {cell: field(k) for cell, k in FIELD.items()}; walk['up step'] = field(4, True)
        f, colours = r.character(who, r.JOB if job is None else job); colours = list(colours) + [(0, 0, 0)] * 256
        for cell, k in FIGHTS.items(): walk[cell] = module_pictures.doubled([bytes(row[k * 16:k * 16 + (24 if k == 11 else 16)]) for row in f.rows], colours)
        return module_pictures.sheet(walk, [field(k) for k in range(6, c.w // 16) if k not in FIELD.values()] + more)

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy V (as on Advance)', 'author': 'built by tools/ff5_module.py from the owner\'s own files', 'version': '1', 'saves': 1,
                'local': True, 'sources': [dict(EDITION)], 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True},
                'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only):
        import ff5_snes_media as S, module_check
        r = self.r; made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        full = lambda pal: list(pal) + [(0, 0, 0)] * (256 - len(pal))
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            made['maps'] = made['maps with two sheets'] = made['squares closed'] = made['squares closed on some sides'] = 0
            for m, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one = self.worlds.built(m, row['map'], folder('tilesets')) if m in self.worlds.WALKED else self.map_advance(m, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                made['maps'] += 1; made['maps with two sheets'] += len(one['sheets']) > 1; made['squares closed'] += sum(x.count('#') for x in one['walls']); made['squares closed on some sides'] += sum(len(x) - x.count('#') - x.count('.') for x in one['walls'])
            begin = T['maps']['rows'][START]['map'] or None
            for c in T['chests']['rows']: c['opened'] = self.opened.get((c['map'], c['x'], c['y']), 0)
            made['chests that are seen to open'] = sum(c['opened'] > 0 for c in T['chests']['rows'])
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(MEMBERS):
                module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            for name, sheet, _walk, _ticks in self.drawn: module_pictures.write(os.path.join(folder('figures'), name + '.png'), sheet)
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy V as a game module, built from your own copy of Final Fantasy V Advance.\nIt is your game: keep it on your machine and give it to nobody.\n')
            made['tables'] = len(T)
        if 'monsters' in only:
            ids = self.monster_ids(); names = self.names['monsters']; made['monsters'] = 0
            for i, m in enumerate(ids):
                try: c, pal = r.monster(m if m < 512 else m - 256)
                except Exception: continue
                S.png(os.path.join(folder('monsters'), names[i] + '.png'), c.w, c.h, c.rows, full(pal), 16); made['monsters'] += 1
        if 'faces' in only:
            for i, n in enumerate(MEMBERS): c, pal = r.portrait(i, 0); S.png(os.path.join(folder('faces'), n + '.png'), c.w, c.h, c.rows, full(pal))
            made['faces'] = len(MEMBERS)
        if 'figures' in only:
            jobs = self.named('jobs', r.names('jobs')); made['figures'] = len(MEMBERS)
            for i, n in enumerate(MEMBERS):
                for j, job in enumerate(jobs):
                    try: r.character(i, j)
                    except Exception: continue                             # Galuf has no pictures for the jobs that Advance added
                    module_pictures.write(os.path.join(folder('figures'), '%s-%s.png' % (n, job)), self.character(i, j)); made['figures'] += 1
        if 'backdrops' in only:
            made['backdrops'] = 0
            for i in range(64):
                try: c, pal = r.background(i)
                except Exception: continue
                S.png(os.path.join(folder('backdrops'), 'unnamed-%d.png' % i), c.w, c.h, c.rows, full(pal)); made['backdrops'] += 1
        if 'music' in only:
            made['music'] = 0
            for i in range(72):
                b = r.song_midi(i)
                if b:
                    with open(os.path.join(folder('music'), 'unnamed-%d.mid' % i), 'wb') as f: f.write(b)
                    made['music'] += 1
        if 'tables' in only:
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, begin if begin and os.path.isfile(d('maps', begin + '.json')) else None), f, ensure_ascii=False, indent=1)
            _m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(_m))   # the card FFSeraph reads
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return made


def check(rom, android=None):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    if android:
        import ff5_android_module; return ff5_android_module.check(android)
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out)
        judged = module_pictures.judged(out); again = module_pictures.redrawn(out, b.picture); grounds = [b.worlds.redrawn(w, tables['maps']['rows'][w]['map'], out) for w in b.worlds.WALKED]
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'magic', 'jobs', 'formations', 'maps', 'texts')}
        names = b.names['monsters']; who, boxes, ways = (tables[k]['rows'] for k in ('people', 'chests', 'exits')); lines = {}
        for m, row in enumerate(tables['maps']['rows']):
            if row['map']:
                with open(os.path.join(out, 'maps', row['map'] + '.json'), encoding='utf-8') as f: lines[m] = json.load(f)['walls']
        shut = lambda r: r.get('there', 1) and lines[r['map']][r['y']][r['x']] == '#'; stand = [sum(map(shut, rows)) for rows in (who, boxes, ways)]
        there = len(who), sum(p['moves'] for p in who), sum(bool(p['says']) for p in who), sum(p['figure'] is None for p in who), sum(p['over'] for p in who), sum(p['heals'] > 0 for p in who), T['talk']
        lie = len(boxes), sum(c['opened'] > 0 for c in boxes), sum(c['gil'] > 0 for c in boxes), sum(c['battle'] >= 0 for c in boxes), len(ways), sum(e['to_map'] >= 0 for e in ways), sum(e['way'] == 1 for e in ways)
    want = {'monsters': 502, 'weapons': 128, 'armour': 96, 'consumables': 32, 'items': 256, 'magic': 256, 'jobs': 26, 'formations': 639, 'shops': 64, 'figures': 5 + len(b.drawn), 'characters': 5, 'maps': 547, 'texts': T['texts'], 'songs': 72, 'bag': 1, 'starting_bag': 0,
            'people': len(who), 'talk': there[-1], 'chests': len(boxes), 'exits': len(ways)}
    return [('the checker of the format reads the module and finds nothing wrong', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', T == want, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 384, 'items': 256, 'magic': 256, 'jobs': 20, 'formations': 512, 'maps': 512, 'texts': lead['texts']} and lead['texts'] > 1500, lead),
            ('every monster has a file name of its own', len(set(names)) == 502 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names)))] + [
            ('maps built, and every sixteenth drawn from the module\'s own files, layer by layer, is the cartridge\'s own picture of it: order of the half planes, layer 3, colour arithmetic', made.get('maps', 0) > 400 and again[0] == again[1] > 25, (made.get('maps'), again)),
            ('who is on the maps in a new game: people and things, who walks, who says something, who is not seen, who is asked over a counter, who makes whole, pages of speech', there == (1245, 170, 404, 117, 159, 5, 435), there),
            ('chests, those seen to open, with gil, with a fight; doors and ways, those to a map of the module, and those back to the world', lie == (341, 295, 37, 38, 1586, 1541, 45), lie),
            ('the ground of the three worlds, drawn from the module\'s own files, is the reader\'s picture square for square', all(x == y for x, y in grounds), grounds),
            ('walls out of the game\'s own properties: squares closed, closed on some sides; people, chests and doors that stand on a closed square', stand[1] > 0.95 * len(boxes) and stand[0] < 0.2 * len(who) and stand[2] < 0.1 * len(ways), (made['squares closed'], made['squares closed on some sides'], stand)),
            ('every sheet of a figure is laid out as Dimensions\' own, and those of the five have every cell of walk and battle', judged.get('sheets', 0) == judged.get('laid out as Dimensions\'') == T['figures'] and judged.get('with every cell of walk and battle') == 5, judged)] + b.worlds.check()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--gba'); ap.add_argument('--android', help='the game data: the .obb itself, or a folder with the files taken out of it'); ap.add_argument('--look', choices=('advance', 'android'), default='advance')
    ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    ap.add_argument('--modules', help='instead of --out: the folder that holds your modules (such as FFSeraph-modules-test/modules); the module is written into its own folder there')
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.modules and not a.out: a.out = os.path.join(a.modules, 'ff5-android' if a.look == 'android' else 'ff5-advance')
    if a.plan: print(PLAN); return 0
    rom = a.gba or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff5', 'gba', '*.gba')))), None)
    if not rom and a.look != 'android': ap.error('Final Fantasy V Advance is needed: --gba ROM or --root ROOT')
    android = None
    if a.look == 'android':
        import ff5_android_module
        android = a.android or os.path.join(a.root or '', 'Analysis', 'ff5', 'android', 'extracted_obb', 'ffv', 'raw')
        if not a.android and not os.path.isdir(android): android = next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff5', 'android', '*.obb')))), android)
        if os.path.isfile(android): android = ff5_android_module.folder_of(android)          # the .obb itself: unpacked into a folder that is thrown away afterwards
        if not os.path.isfile(os.path.join(android, 'mpkh0.dat')): ap.error('the files of the Android game are needed: --android OBB or FOLDER, or --root ROOT')
    if a.check:
        bad = 0
        for what, ok, said in check(rom, android): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if android and not a.plan:                                 # the module of Android is built from Android alone
        import ff5_android_module
        if not a.out: ap.error('--out DIR/modules/ff5-android, or --modules DIR/modules, is needed')
        inside = os.path.abspath(a.out)
        while inside != os.path.dirname(inside):
            if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
            inside = os.path.dirname(inside)
        for k, v in ff5_android_module.Android(android).write(a.out, [k for k in a.only.split(',') if k in ff5_android_module.KINDS] if a.only != ','.join(KINDS) else list(ff5_android_module.KINDS)).items(): print('%-20s %d' % (k, v))
        print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
        return 0
    if not a.out: ap.error('--out DIR/modules/ff5-advance or DIR/modules/ff5-android, or --modules DIR/modules, is needed')
    inside = os.path.abspath(a.out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    only = [k for k in a.only.split(',') if k in KINDS]
    for k, v in Builder(rom).write(a.out, only).items(): print('%-30s %d' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
    return 0


if __name__ == '__main__': sys.exit(main())
