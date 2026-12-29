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
  maps/, tilesets/     Advance look: the two planes of a map on a sheet of its own squares, 16 dots.
                       The module of Android (--look android) is built from Android alone: its own tables and numbers, its maps as they are with
                       walls, its pictures, songs as Ogg and twelve languages (docs/games/ff5-module.md)
  monsters/, faces/, figures/, backdrops/, music/     Advance's pictures and the songs as MIDI

Not in the module of Advance yet: walls of its own (its tile properties are not read; with the Android game beside it, Android's walls are laid on the maps both have), doors, chests, people, scenes; the worlds; songs with sound."""


class Builder:
    def __init__(self, rom, walls=None):
        """``walls``: the folder of the Android game, whose walls are laid on the maps it shares with the cartridge; without it every square is free."""
        import ff5_gba_media, ff5_script, ff5_concord
        self.r = ff5_gba_media.Advance(rom); self.s = ff5_script.Script(self.r); self.c = ff5_concord.Concord(); self.android = None; self.walls_from = walls; self._walls = None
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
        people = list(MEMBERS); side = 32
        T['figures'] = self.table('figures', {'name': 'text', 'cell_w': 'u16', 'cell_h': 'u16', 'foot_x': 'u16', 'foot_y': 'u16', 'walk': 'list:u8', 'ticks': 'u8'},
                                  [{'name': n, 'cell_w': side, 'cell_h': side, 'foot_x': side // 2, 'foot_y': side, 'walk': [1, 0], 'ticks': 3} for n in people],
                                  'the walking figures of the five (field sprites 0x4D to 0x51): two pictures a way, each dot doubled')
        T['characters'] = self.table('characters', {'name': 'text', 'face': 'text', 'figure': 'ref:figures'}, [{'name': n.capitalize(), 'face': n + '.png', 'figure': i} for i, n in enumerate(people)],
                                     'the five; no table of the game lists them: the names are the recipe\'s')
        places = r.names('places'); taken = set(); rows = []
        for m in range(r.MAPS):
            place = places[m] if m < len(places) else ''
            rows.append({'name': place, 'map': slug('%s %d' % (place or 'unnamed', m), m, taken) if self.has_map(m) else '', 'lead': self.lead('maps', m)})
        T['maps'] = self.table('maps', {'name': 'text', 'map': 'text'}, rows, 'the maps of Advance; name: the place as the game writes it; map: its file in maps/, empty where none is built (the worlds and maps without a tilemap)')
        rows = []
        for i in range(len(r.strings())):
            try: en = r.text(i)
            except Exception: en = ''
            rows.append({'en': en, 'lead': self.lead('messages', i)})
        T['texts'] = self.table('texts', {'en': 'text'}, rows, 'the texts as Advance numbers them; signs of the game stand as <hex>')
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

    def walls(self, m):
        """(lines of walls, squares told) of a map of the cartridge's numbers: the walls of the Android maps that lie on it (data/ff5_concord.json: a square
        of Android + its offset is the square here). Squares no Android map tells stay free."""
        if self._walls is None:
            self._walls = {}
            if self.walls_from:
                import ff5_android_module
                a = ff5_android_module.Android(self.walls_from); pair = self.c.pair('maps', 'android') or {'from': {}, 'offsets': {}}
                for n, info, layers, floors, _events in a.maps():
                    lead = pair['from'].get(str(n)); off = pair['offsets'].get(str(n))
                    if lead is not None and off and layers: self._walls.setdefault(lead, []).append((a.walls(info, layers, floors)[0], off))
        grid = [['.'] * 64 for _ in range(64)]; told = set()
        for rows, (dx, dy) in self._walls.get(self.lead('maps', m), []):
            for y, line in enumerate(rows):
                for x, c in enumerate(line):
                    q = ((x + dx) % 64, (y + dy) % 64)
                    if q not in told or c == '.': grid[q[1]][q[0]] = c            # where two Android maps tell a square, free wins
                    told.add(q)
        return [''.join(r) for r in grid], len(told)

    def map_advance(self, m, name, tilesets):
        """The map as a map of a module: its squares on sheets of its own (NAME-1, NAME-2), a square of the game a tile here."""
        import ff5_snes_media as S
        walls, told = self.walls(m); self.told = told
        layers = self.planes(m); c, pal = self.r.tileset(m); used = sorted({v for t in layers for v in t}); number = {v: i + 1 for i, v in enumerate(used)}; sheets = []
        for k in range(len(used) // 256 + 1):
            mine = [v for v in used if number[v] // 256 == k]
            if not mine: continue
            rows = [bytearray(256) for _ in range(16 * (max(number[v] % 256 for v in mine) // 16 + 1))]
            for v in mine:
                t = number[v] % 256
                for y in range(16): rows[t // 16 * 16 + y][t % 16 * 16:t % 16 * 16 + 16] = c.rows[v // 16 * 16 + y][v % 16 * 16:v % 16 * 16 + 16]
            rows = [bytes(v for v in row for _ in (0, 1)) for row in rows for _ in (0, 1)]                      # each dot doubled: FFSeraph's field walks squares of 32
            S.png(os.path.join(tilesets, '%s-%d.png' % (name, k + 1)), 512, len(rows), rows, list(pal) + [(0, 0, 0)] * (256 - len(pal)), 16); sheets.append('%s-%d' % (name, k + 1))
        return {'map': name, 'size': [64, 64], 'dots': 32, 'sheets': sheets, 'layers': [{'under': True, 'tiles': [[number[t[y * 64 + x]] for x in range(64)] for y in range(64)]} for t in layers],
                'walls': walls, 'start': dict(zip(('y', 'x'), min((abs(x - 32) + abs(y - 32), y, x) for y in range(64) for x in range(64) if walls[y][x] == '.')[1:]), facing='down')}

    def walker(self, who):
        """(width, height, rows, palette) of a member's walking sheet: rows up, down, left, right; column 0 stands, column 1 steps; each dot doubled."""
        c = self.r.npc(0x4D + who); cell = lambda k, mirror: [bytes(reversed(c.rows[y][k * 16:k * 16 + 16])) if mirror else bytes(c.rows[y][k * 16:k * 16 + 16]) for y in range(16)]
        grid = [[cell(4, False), cell(4, True)], [cell(0, False), cell(1, False)], [cell(2, False), cell(3, False)], [cell(2, True), cell(3, True)]]   # up steps by turning its one picture round, as the game does
        rows = []
        for line in grid:
            for y in range(16):
                r = b''.join(bytes(v for v in part[y] for _ in (0, 1)) for part in line); rows += [r, r]
        return 64, 128, rows, self.r.npc_palette(0x4D + who)

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy V (%s)' % ('maps as on Android' if self.android else 'as on Advance'), 'author': 'built by tools/ff5_module.py from the owner\'s own files', 'version': '1', 'saves': 1,
                'local': True, 'sources': [dict(EDITION)] + ([{'game': 'ff5', 'edition': 'android'}] if self.android else []), 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True},
                'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only):
        import ff5_snes_media as S, module_check
        r = self.r; made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        full = lambda pal: list(pal) + [(0, 0, 0)] * (256 - len(pal))
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            if True:                                                   # (the module of Android has a builder of its own)
                made['maps'] = made['maps with two sheets'] = 0
                for m, row in enumerate(T['maps']['rows']):
                    if not row['map']: continue
                    one = self.map_advance(m, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                    with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                    with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                    made['maps'] += 1; made['maps with two sheets'] += len(one['sheets']) > 1; made['maps with walls from Android'] = made.get('maps with walls from Android', 0) + bool(self.told)
                begin = T['maps']['rows'][START]['map'] or None
        elif self.android:
            for row in T['maps']['rows']: row['map'] = ''
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(MEMBERS):
                w, h, rows, pal = self.walker(i); S.png(os.path.join(folder('figures'), n + '.png'), w, h, rows, full(pal), 16)
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy V as a game module, built from your own copy of Final Fantasy V Advance%s.\nIt is your game: keep it on your machine and give it to nobody.\n' % (' and of the Android game' if self.android else ''))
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
                    try: c, pal = r.character(i, j)
                    except Exception: continue
                    S.png(os.path.join(folder('figures'), '%s-%s-battle.png' % (n, job)), c.w, c.h, c.rows, full(pal), 16); made['figures'] += 1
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


def sheet(path, dots=16):
    """The lines of a PNG with a palette, as numbers of colours."""
    import zlib
    with open(path, 'rb') as f: b = f.read()
    p = 8; data = b''
    while p < len(b):
        n, t = struct.unpack('>I4s', b[p:p + 8]); c = b[p + 8:p + 8 + n]; p += 12 + n
        if t == b'IHDR': w, h = struct.unpack('>II', c[:8])
        if t == b'IDAT': data += c
    raw = zlib.decompress(data); rows = [raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h)]
    if dots == 32:                                             # written with each dot doubled: the same picture at half the size, or nothing if a dot was not doubled
        if any(rows[y] != rows[y + 1] or rows[y][0::2] != rows[y][1::2] for y in range(0, h, 2)): return [b'' for _ in range(h // 2)]
        rows = [rows[y][0::2] for y in range(0, h, 2)]
    return rows


def redrawn(folder, rom, every=8):
    """(planes equal, planes tried): every `every`th map of the Advance module, each plane drawn again from the module's own sheets against the game's own
    sheet of tiles laid by the game's plane."""
    import ff5_gba_media
    r = ff5_gba_media.Advance(rom); b = Builder(rom); same = tried = 0
    with open(os.path.join(folder, 'tables', 'maps.json'), encoding='utf-8') as f: rows = json.load(f)['rows']
    for m, row in enumerate(rows):
        path = os.path.join(folder, 'maps', row['map'] + '.json')
        if not row['map'] or not os.path.isfile(path) or m % every: continue
        with open(path, encoding='utf-8') as f: d = json.load(f)
        sheets = [sheet(os.path.join(folder, 'tilesets', x + '.png'), d['dots']) for x in d['sheets']]; c, _pal = r.tileset(m)
        for layer, plane in zip(d['layers'], b.planes(m)):
            ok = True
            for y in range(64):
                for x in range(64):
                    v = layer['tiles'][y][x]; t = plane[y * 64 + x]
                    for k in range(16):
                        if sheets[v >> 8][(v & 255) // 16 * 16 + k][(v & 255) % 16 * 16:(v & 255) % 16 * 16 + 16] != bytes(c.rows[t // 16 * 16 + k][t % 16 * 16:t % 16 * 16 + 16]): ok = False; break
                    if not ok: break
                if not ok: break
            tried += 1; same += ok
    return same, tried


def check(rom, android=None):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    if android:
        import ff5_android_module; return ff5_android_module.check(android)
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out)
        again = None if android else redrawn(out, rom)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'magic', 'jobs', 'formations', 'maps', 'texts')}
        names = b.names['monsters']
    want = {'monsters': 502, 'weapons': 128, 'armour': 96, 'consumables': 32, 'items': 256, 'magic': 256, 'jobs': 26, 'formations': 639, 'shops': 64, 'figures': 5, 'characters': 5, 'maps': 547, 'texts': T['texts'], 'songs': 72, 'bag': 1, 'starting_bag': 0}
    if android: want['maps_android'] = 582
    return [('the checker of the format reads the module and finds nothing wrong', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', T == want, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 384, 'items': 256, 'magic': 256, 'jobs': 20, 'formations': 512, 'maps': 512, 'texts': lead['texts']} and lead['texts'] > 1500, lead),
            ('every monster has a file name of its own', len(set(names)) == 502 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names)))] + ([
            ('maps built, and each plane of every eighth drawn again from the module\'s own sheets is the game\'s', made.get('maps', 0) > 400 and again[0] == again[1] > 50, (made.get('maps'), again))] if not android else [
            ('Android\'s maps built as they are, each naming the map of Advance it lies on', made.get('maps', 0) > 500 and sum(row['lead'] >= 0 for row in tables['maps_android']['rows']) == 449, (made.get('maps'), made.get('tilesets'), sum(row['lead'] >= 0 for row in tables['maps_android']['rows'])))])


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
    walls = a.android or os.path.join(a.root or '', 'Analysis', 'ff5', 'android', 'extracted_obb', 'ffv', 'raw')
    if os.path.isfile(walls): import ff5_android_module; walls = ff5_android_module.folder_of(walls)
    for k, v in Builder(rom, walls if os.path.isfile(os.path.join(walls, 'mpkh0.dat')) else None).write(a.out, only).items(): print('%-30s %d' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
    return 0


if __name__ == '__main__': sys.exit(main())
