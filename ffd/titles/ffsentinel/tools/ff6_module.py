#!/usr/bin/env python3
"""Final Fantasy VI as a game module of FFSeraph (format module/1, docs/modules/format.md), built locally from the owner's own Final Fantasy VI Advance.

  python3 -B tools/ff6_module.py --plan                                         # what the recipe takes from where
  python3 -B tools/ff6_module.py --root ROOT --check                            # build the tables and maps into a folder of their own, check them, throw them away
  python3 -B tools/ff6_module.py --root ROOT --out DIR/modules/ff6-advance      # the module
  ... --only tables,maps                                                        # some kinds only: tables, monsters, faces, figures, tilesets, maps, music

ROOT holds `Analysis/ff6/gba/*.gba`; or --gba ROM. Every version of this game keeps the cartridge's numbers (docs/games/ff6-concord.md), so a row's
number is its number in the Japanese cartridge; the column `lead` says so, and -1 marks what Advance adds. Android is this ROM in Japanese with its
pictures redrawn and its sound recorded, inside an archive too large to read here; its look can be laid over these numbers later
(docs/games/ff6-module.md). The module is the owner's game: it is written outside every repository and never given on. Read-only; standard library only.
"""
import argparse, glob, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff4_module import slug, kind, plain
import module_pictures, module_ways
FRONT = '.123'
#: cell of a character's sheet: pose of the table at C0/CD6C. The walk: of each three the middle one stands [HIGH: looked at]. FIGHTS: the cartridge's own program, run on the bench, waits in C,
#: walks in 6, 7, 8, strikes with D and then 6, casts and uses with F, falls to 9 and back in its leaps [HIGH]; A, B, E, 10, 11 by sight [MEDIUM]. FIELD by sight
WALK = {'down': 1, 'down step': 0, 'down other step': 2, 'up': 4, 'up step': 3, 'up other step': 5, 'left': 7, 'left step': 6, 'left other step': 8}
FIELD = {'fallen forward': 0x12, 'eyes shut': 0x13, 'waves': 0x1A, 'waves wide': 0x19}
FIGHTS = {'waits': 0x0C, 'guards': 0x0A, 'strides': 6, 'strikes': 0x0D, 'kneels': 9, 'is hit': 0x0B, 'chants': 0x10, 'chants on': 0x11, 'arm raised': 0x0E, 'cheers': 0x0F, 'walks on': 8}

EDITION = {'game': 'ff6', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'tilesets', 'maps', 'music')
START = 20                                                    # the map a test begins on: Narshe
PARTY = 14                                                    # the first fourteen characters are the ones who join for good
SCRIPTS = 0xA0000
RULESET = {'name': 'ff6', 'party': {'active': 4, 'reserve': 10, 'parties': 3}, 'turns': 'ff6-atb', 'growth': ['ff6-levels'], 'abilities': ['ff6-espers'],
           'resources': ['mp', 'items'], 'equipment': 'ff6-equipment', 'battle': 'ff6-battle', 'monsters': 'ff6-ai',
           'menus': ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
#: table of the module: the tables of schemas/ff6_snes.json that make it, side by side; the list of names; the kind of the concordance
RECORDS = {'monsters': (('monsters', 'steal_drop', 'control', 'sketch'), 'monsters', 'monsters'), 'items': (('items',), 'items', 'items'), 'magic': (('magic',), 'magic', 'magic'),
           'espers': (('espers',), 'espers', 'espers'), 'party_records': (('characters',), 'characters', 'characters'), 'formations': (('formations', 'formation_flags'), None, 'formations'),
           'shops': (('shops',), None, 'shops'), 'commands': (('commands',), 'commands', None), 'levels': (('experience', 'hp_growth', 'mp_growth'), None, None)}
PLAN = """The recipe of the module `ff6-advance` (source: Final Fantasy VI Advance, USA; rows keep the game's numbers, which are the cartridge's)

  tables/monsters, items, magic, espers, formations, shops, commands, levels      the game's tables, column for column (schemas/ff6_snes.json)
  tables/party_records   the 64 records of those who can stand in the party;  tables/characters: the fourteen who join, with face and walking figure
  tables/maps            the 431 maps: place, file in maps/, song, the cartridge's map
  tables/people, triggers, exits, chests     what stands on each map (tools/ff6_script.py); an event is its place in the script area
  tables/texts           the 3,262 dialogues;  tables/songs: the 85 songs
  maps/, tilesets/       every half of a map's three planes in the game's order with its colour mixing, on sheets of its own squares, each dot doubled; walls, and who stands before what, from the tile properties
  monsters/, faces/, figures/, music/     the game's pictures and its songs as MIDI

Not in the module yet: battle grounds, the worlds, layer 3, scenes (the scripts themselves), songs with sound, Android's look."""


class Builder:
    def __init__(self, rom):
        import ff6_gba, ff6_concord
        self.r = ff6_gba.Advance(rom); self.s = ff6_gba.AdvanceScript(self.r); self.c = ff6_concord.Concord(); self.id = 'ff6-advance'; self.names = {}
        self.source = lambda where: {**EDITION, 'from': where}

    def lead(self, what, n): v = self.c.back(what, n, 'gba-usa'); return -1 if v is None else v

    def table(self, name, columns, rows, where):
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k in kinds: continue
            v = [row[k] for row in rows]; kinds[k] = 'list:' + kind([x for one in v for x in one]) if isinstance(v[0], list) else kind(v)
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    def fields(self, name, i):
        """A row of a table of the schema as {column: number or list}; {} where Advance has no such row."""
        if name not in self.r.sizes: return {}
        at, size, n = self.r.sizes[name]
        if i >= n: return {}
        raw = self.r.b[at + size * i:at + size * i + size]; out = {}; fields = self.r.schema['tables'][name].get('fields') or [{'key': name, 'at': 0, 'width': size}]
        for f in fields:
            k = f.get('count'); w = f['width'] // k if k else f['width']; part = raw[f['at']:f['at'] + f['width']]
            vals = [int.from_bytes(part[q * w:(q + 1) * w], 'little') for q in range(k or 1)]; out[plain(f['key'])] = vals if k else vals[0]
        return out

    def named(self, what, titles):
        if what not in self.names: taken = set(); self.names[what] = [slug(t, i, taken) for i, t in enumerate(titles)]
        return self.names[what]

    def tables(self):
        r, s = self.r, self.s; T = {}
        for name, (parts, names, concord) in RECORDS.items():
            titles = r.names(names) if names else []; rows = []
            for i in range(r.sizes[parts[0]][2]):
                row = {'name': titles[i] if i < len(titles) else ''} if names else {}
                for p in parts: row.update(self.fields(p, i))
                if concord: row['lead'] = self.lead(concord, i)
                rows.append(row)
            keep = set.intersection(*[set(x) for x in rows]); rows = [{k: v for k, v in x.items() if k in keep} for x in rows]
            T[name] = self.table(name, {'name': 'text'} if names else {}, rows, ', '.join(parts) + ' of schemas/ff6_snes.json, where data/ff6_gba.json places them')
        files = self.named('monsters', [x['name'] for x in T['monsters']['rows']])
        for i, row in enumerate(T['monsters']['rows']): row['picture'] = files[i] + '.png'
        T['monsters']['columns']['picture'] = 'text'
        people = self.named('party', [x['name'] for x in T['party_records']['rows'][:PARTY]])
        T['figures'] = self.table('figures', *module_pictures.table(people),
                                  'field sprites 0 to 13, each a sheet as Dimensions lays its own out (tools/module_pictures.py): the poses of the table at C0/CD6C, each dot doubled')
        T['characters'] = self.table('characters', {'name': 'text', 'face': 'text', 'figure': 'ref:figures', 'record': 'ref:party_records'},
                                     [{'name': T['party_records']['rows'][i]['name'], 'face': n + '.png', 'figure': i, 'record': i, 'lead': i} for i, n in enumerate(people)], 'the fourteen who join for good: the first records, portraits and field sprites')
        taken = set(); rows = []
        for m in range(s.maps):
            place = s.place(m); i = r.map_info(m)
            rows.append({'name': place, 'title': place, 'map': slug('%s %d' % (place or 'unnamed', m), m, taken) if self.has_map(m) else '', 'song': i['song'], 'lead': self.lead('maps', m)})
        T['maps'] = self.table('maps', {'name': 'text', 'title': 'text', 'map': 'text'}, rows, 'the map headers; name: the place as the game writes it; map: its file in maps/, empty for the worlds and maps without a first plane')
        place = lambda e: -1 if e is None else e - SCRIPTS; P, G, X, C = [], [], [], []
        for m in range(s.maps):
            for n in s.npcs(m): P.append({'map': m, **{k: v for k, v in n.items() if k not in ('raw', 'event')}, 'event': place(n['event'])})
            for t in s.triggers(m): G.append({'map': m, 'x': t['x'], 'y': t['y'], 'event': place(t['event'])})
            for e in s.exits(m): X.append({'map': m, **{k: v for k, v in e.items() if k != 'map'}, 'to_number': e['map'], 'to_map': e['map'] if e['map'] < s.maps else -1, 'way': int(e['map'] == 0x1FF), 'remembers': e['sets_way_back'], 'facing_to': (0, 3, 1, 2)[e['facing']]})
            for c in s.chests(m): C.append({'map': m, 'x': c['x'], 'y': c['y'], 'flag': c['flag'], 'holds': ('empty', 'item', 'gil', 'battle').index(c['kind']), 'value': c['value']})
        about = '; event: its place in the script area (the offset from the start of the scripts), -1 where it has none'
        T['people'] = self.table('people', {'map': 'ref:maps', 'event': 'i32'}, P, 'the people of each map (tools/ff6_script.py)' + about)
        T['triggers'] = self.table('triggers', {'map': 'ref:maps', 'event': 'i32'}, G, 'squares that begin an event when stepped on' + about)
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32', 'to_number': 'i32'}, X, 'the exits of each map: square, size, the map and square of arrival (to_number: as the game writes it; to_map: its row, -1 for "the map before"); ' + module_ways.SAYS + '; facing_to: facing (0 up, 1 right, 2 down, 3 left) as every module counts it')
        T['chests'] = self.table('chests', {'map': 'ref:maps'}, C, 'the chests of each map; holds: 0 nothing, 1 an item (value: its number), 2 gil (value), 3 a battle (value: its number)')
        T['texts'] = self.table('texts', {'en': 'text'}, [{'en': r.dialogue(i), 'lead': i if i < 3084 else -1} for i in range(r.DIALOGUES)], 'the dialogues as the scripts number them; signs of the game stand as <hex>')
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': '', 'file': 'unnamed-%d.mid' % i, 'lead': i} for i in range(85)], 'the 85 songs under the cartridge\'s numbers; the game writes no titles')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': len(T['items']['rows']), 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [],
                                       "a new game's bag is not read for this game: no row is written, which does not say that the bag is empty")
        return T

    # ---- maps
    def has_map(self, m):
        if m < 3: return False
        i = self.r.map_info(m)
        try: first = self.r.layer(i['tilemaps'][0])
        except Exception: return False
        return bool(first) and len(first) >= i['sizes'][0][0] * i['sizes'][0][1]

    def walls(self, m, w, h, first):
        """Lines of walls from the properties of the first plane's tiles: closed where the low three bits of the first byte are all set."""
        p = self.r.properties(self.r.map_info(m)['tile_properties']); return [''.join('#' if p[first[y * w + x]] & 7 == 7 else '.' for x in range(w)) for y in range(h)]

    def fronts(self, m, w, h, first):
        """Lines of marks: whose upper part (bit 3 of the first byte) and lower part (bit 4) lies before the front halves of the planes: the program gives the figure's objects
        priority 3 there instead of 2 (C0/4FAC, 7C3C) [HIGH]. Its upper object is 16 x 16 dots, the lower 16 x 8: rows 0 to 31 and 32 to 47 of a doubled figure."""
        p = self.r.properties(self.r.map_info(m)['tile_properties']); return [''.join('.' if p[first[y * w + x]] & 7 == 7 else FRONT[p[first[y * w + x]] >> 3 & 3] for x in range(w)) for y in range(h)]

    def composed(self, m):
        """(width, height, layers, squares) of a map as the picture chip lays it (module_pictures.planes): the halves of the three planes in the console's order, mixed by the colour arithmetic at C0/FE00."""
        import ff6_snes_media
        r = self.r; i = r.map_info(m); T4, T2, P3 = r.map_tiles(i); pal = ff6_snes_media.colours(r.cut(r.at(0x2DC480) + 256 * i['palette'], 256)); w, h = i['sizes'][0]
        maths, main, sub = r.cut(r.at(0xFE00) + 3 * i['maths'], 3); main |= 1; rates = r.cut(r.at(0xFE44) + 8 * i['scroll'], 4); tile = {}; halves = {}
        for l in range(3):
            n = i['tilemaps'][l]
            if not n or not (main | sub) >> l & 1: continue
            try: M = r.layer(n)
            except Exception: continue
            lw, lh = i['sizes'][l]; ox, oy = i['offsets'][l] if l == 0 or rates[2 * l - 2] == 16 else (0, 0); M = M + bytes(max(0, lw * lh - len(M)))
            tile[l] = [M[(y + oy) % lh * lw + (x + ox) % lw] for y in range(h) for x in range(w)]; ts = None if l == 2 else r.tileset(i['tilesets'][l]); T = T2 if l == 2 else T4
            for t in set(tile[l]):
                corners = []
                for q in range(4):
                    if l == 2: f = t >> 6; e = ((t & 63) * 4 + (q ^ f)) | (P3[t & 63] & 0x1C) << 8 | i['bg3_priority'] << 13 | f << 14
                    else: e = ts[t][q]
                    corners.append((T[(e & 0x3FF) % len(T)], r.shade3(e >> 10 & 7) if l == 2 else (e >> 10 & 7) * 16, e >> 14 & 1, e >> 15 & 1, e >> 13 & 1))
                halves[l, t] = module_pictures.halves(corners)
        return (w, h, *module_pictures.planes(w, h, tile, halves, pal, maths, main, sub))

    def map_built(self, m, name, tilesets):
        w, h, layers, squares = self.composed(m); names = module_pictures.tilesets(tilesets, name, squares)
        first = self.r.layer(self.r.map_info(m)['tilemaps'][0]); walls = self.walls(m, w, h, first); front = self.fronts(m, w, h, first)
        if not any('.' in line for line in walls): walls = ['.' * w] * h
        y0, x0 = min((abs(x - w // 2) + abs(y - h // 2), y, x) for y in range(h) for x in range(w) if walls[y][x] == '.')[1:]
        return {'map': name, 'size': [w, h], 'dots': 32, 'sheets': names, 'layers': layers,
                'walls': walls, **({'front': front} if any(set(line) != {'.'} for line in front) else {}), 'start': {'x': x0, 'y': y0, 'facing': 'down'}}

    def character(self, sprite, battle=True):
        """The sheet of field sprite `sprite` (module_pictures.py), each dot doubled; None for a thing that does not walk. The party's sprites are the same in battle; what Dimensions has no cell for comes below."""
        r = self.r; held = r.POSES_OF.get(r.sprite_span(sprite)[1] // 32, ())
        if not set(range(9)) <= set(held): return None
        pal = list(r.sprite_palette(sprite)) + [(0, 0, 0)] * 256; pose = lambda k: module_pictures.doubled([bytes(row) for row in r.frame(sprite, k).rows], pal); poses = {cell: pose(k) for cell, k in WALK.items()}
        if 0x27 in held:
            poses.update({cell: pose(k) for cell, k in {**FIELD, **FIGHTS}.items()}); at = r.sprite_at(sprite)
            if max(held) > 0x27: poses['lies'] = module_pictures.doubled(self.fallen(at), pal)
            else: poses.pop('lies', None)
        if 0x2D in held and len({v for row in r.frame(sprite, 0x2D).rows for v in row}) > 2: poses['fallen forward'] = pose(0x2D)     # people's own; two sprites hold only a mark of one colour there
        used = {0x2D, *WALK.values(), *(FIELD.values() if 0x27 in held else ()), *(FIGHTS.values() if 0x27 in held else ())}
        return module_pictures.sheet(poses, [pose(k) for k in held if k not in used], battle=battle and 0x27 in held)

    def fallen(self, at):
        """24 x 16 dots: the member lying in battle, tiles 87 to 92 of the sheet, in no pose of the table."""
        r = self.r; rows = [bytearray(24) for _ in range(16)]
        for k, t in enumerate(r.FALLEN):
            for y, line in enumerate(r.tiles(r.b[at + 32 * t:at + 32 * t + 32], 4)[0]): rows[k // 3 * 8 + y][k % 3 * 8:k % 3 * 8 + 8] = bytes(line)
        return [bytes(x) for x in rows]

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy VI (as on Advance)', 'author': 'built by tools/ff6_module.py from the owner\'s own files', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)], 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only):
        import ff5_snes_media as S, module_check
        r = self.r; made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        full = lambda pal: list(pal) + [(0, 0, 0)] * (256 - len(pal))
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            made['maps'] = made['squares'] = made['squares closed'] = 0
            for m, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one = self.map_built(m, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                made['maps'] += 1; made['squares'] += one['size'][0] * one['size'][1]; made['squares closed'] += sum(line.count('#') for line in one['walls'])
            begin = T['maps']['rows'][START]['map'] or None
        else:
            for row in T['maps']['rows']: row['map'] = ''
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(self.names['party']):
                module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy VI as a game module, built from your own copy of Final Fantasy VI Advance.\nIt is your game: keep it on your machine and give it to nobody.\n')
            made['tables'] = len(T)
        if 'monsters' in only:
            made['monsters'] = 0
            for i, n in enumerate(self.names['monsters']):
                try: c, pal = r.monster_image(i)
                except Exception: continue
                S.png(os.path.join(folder('monsters'), n + '.png'), c.w, c.h, c.rows, full(pal), 16); made['monsters'] += 1
        if 'faces' in only:
            made['faces'] = 0
            for i in range(19):
                try: c, pal = r.portrait(i)
                except Exception: continue
                S.png(os.path.join(folder('faces'), (self.names['party'][i] if i < PARTY else 'unnamed-%d' % i) + '.png'), c.w, c.h, c.rows, full(pal)); made['faces'] += 1
        if 'figures' in only:
            made['figures'] = len(self.names['party']); made['people as sheets of a character'] = 0
            for i in range(PARTY, 165):
                who = self.character(i)
                if who: module_pictures.write(os.path.join(folder('figures'), 'unnamed-%d.png' % i), who); made['figures'] += 1; made['people as sheets of a character'] += 1; continue
                try: c, pal = r.sprite(i)
                except Exception: continue
                S.png(os.path.join(folder('figures'), 'unnamed-%d.png' % i), c.w, c.h, c.rows, full(pal), 16); made['figures'] += 1
        if 'music' in only:
            made['music'] = 0
            for i in range(85):
                try: b = r.song_midi(i)
                except Exception: b = None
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


def check(rom):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    from collections import Counter
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'magic', 'espers', 'formations', 'shops', 'maps', 'texts')}
        judged = module_pictures.judged(out); again = module_pictures.redrawn(out, lambda n: b.r.map_image(n)[2]); stand = Counter(); walls = {}
        for m, row in enumerate(tables['maps']['rows']):
            if row['map']:
                with open(os.path.join(out, 'maps', row['map'] + '.json'), encoding='utf-8') as f: walls[m] = json.load(f)['walls']
        for kind_, key in (('exits', 'exits'), ('chests', 'chests')):
            for x in tables[kind_]['rows']:
                w = walls.get(x['map'])
                if w and x['y'] < len(w) and x['x'] < len(w[0]): stand[key] += 1; stand[key + ' on a free square'] += w[x['y']][x['x']] == '.'
        closed = 0; clear = 0                                                     # a witness inside the properties: the tiles closed by the first byte are those with bits 4 to 6 of the second
        for i in range(42):
            try: p = b.r.properties(i)
            except Exception: continue
            for t in range(256):
                one = p[t] & 7 == 7; two = p[256 + t] & 0x70 == 0x70; closed += one or two; clear += one and two
        names = b.names['monsters']
    share = made['squares closed'] / made['squares']
    return [('the checker of the format reads the module and finds nothing wrong', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', (T['monsters'], T['items'], T['magic'], T['espers'], T['formations'], T['shops'], T['maps'], T['characters'], T['figures'], T['texts'], T['songs']) == (423, 271, 256, 31, 645, 128, 431, 14, 14, 3262, 85) and T['people'] > 2200 and T['exits'] > 1300 and T['chests'] == 312, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 384, 'items': 256, 'magic': 256, 'espers': 27, 'formations': 576, 'shops': 128, 'maps': 415, 'texts': 3084}, lead),
            ('every monster has a file name of its own', len(set(names)) == 423 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names))),
            ('maps built with walls; both bytes of the properties tell the same tiles closed; exits lie on free squares and chests are closed ones', made['maps'] > 380 and 0.2 < share < 0.7 and clear > 0.9 * closed and stand['exits on a free square'] > 0.8 * stand['exits'] and stand['chests on a free square'] < 0.1 * stand['chests'], (made['maps'], round(share, 3), (clear, closed), dict(stand))),
            ('the sheets of the members are laid out as Dimensions\' own, every cell of walk and battle filled, and nobody stands in a stride', judged.get('sheets', 0) == judged.get('laid out as Dimensions\'') == judged.get('with every cell of walk and battle') and judged.get('feet further apart in the step to the side', 0) == judged['sheets'], judged),
            ('every sixteenth map drawn from the module\'s own files, layer by layer, is the cartridge\'s own picture of it: order of the half planes, layer 3, colour arithmetic', again[0] == again[1] > 20, again)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--gba'); ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    ap.add_argument('--modules', help='instead of --out: the folder that holds your modules (such as FFSeraph-modules-test/modules); the module is written into its own folder there')
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.modules and not a.out: a.out = os.path.join(a.modules, 'ff6-advance')
    if a.plan: print(PLAN); return 0
    rom = a.gba or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff6', 'gba', '*.gba')))), None)
    if not rom: ap.error('Final Fantasy VI Advance is needed: --gba ROM or --root ROOT')
    if a.check:
        bad = 0
        for what, ok, said in check(rom): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/ff6-advance, or --modules DIR/modules, is needed')
    inside = os.path.abspath(a.out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    for k, v in Builder(rom).write(a.out, [k for k in a.only.split(',') if k in KINDS]).items(): print('%-16s %d' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
    return 0


if __name__ == '__main__': sys.exit(main())
