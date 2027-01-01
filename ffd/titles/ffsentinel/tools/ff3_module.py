#!/usr/bin/env python3
"""Final Fantasy III as a game module of FFSeraph (format module/1, docs/modules/format.md), built locally from the owner's own Famicom cartridge.

  python3 -B tools/ff3_module.py --plan                                         # what the recipe takes from where
  python3 -B tools/ff3_module.py --root ROOT --check                            # build the tables and maps into a folder of their own, check them, throw them away
  python3 -B tools/ff3_module.py --root ROOT --out DIR/modules/ff3-famicom      # the module
  ... --only tables,maps                                                        # some kinds only: tables, monsters, figures, backdrops, tilesets, maps, music

ROOT holds `Analysis/ff3/nes/` with the Japanese cartridge and, if the owner has it, the fan translation (the translated file, or its patch as .ips
or .zip); or --nes ROM and --english FILE. The Japanese cartridge is the lead of this game's concordance (docs/games/ff3-concord.md), so a row's
number is the game's own; the column `remake` names the partner in the 3D remake where one is known (-1 or empty: none). With the translation every
name and text has an English twin (`name_en`, `en`) and files are named in English; without it they are `unnamed-NUMBER`. The module is the owner's
game: it is written outside every repository and never given on. Read-only; standard library only.
"""
import argparse, functools, glob, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff4_module import slug, kind
import module_people, module_pictures, module_vehicles, module_ways

EDITION = {'game': 'ff3', 'edition': 'nes-japan'}
KINDS = ('tables', 'monsters', 'figures', 'backdrops', 'tilesets', 'maps', 'music')
START = 114                                                   # the map a test begins on: Ur
RULESET = {'name': 'ff3', 'party': {'active': 4, 'reserve': 0, 'parties': 1}, 'turns': 'ff3-rounds', 'growth': ['ff3-levels'], 'abilities': ['ff3-jobs'],
           'resources': ['items'], 'equipment': 'ff3-equipment', 'battle': 'ff3-battle', 'monsters': 'ff3-ai',
           'menus': ['items', 'magic', 'jobs', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
#: cell of a character's sheet (module_pictures.py): pose in battle. Which moment a pose belongs to is not read in the program yet: by sight [MEDIUM; the last three LOW]
FIGHTS = {'waits': 'stands (2)', 'guards': 'pose 5', 'strides': 'steps (1)', 'strikes': 'pose 6', 'kneels': 'tiles 8 to 13 (3)', 'arm raised': 'pose 7', 'cheers': 'tiles 24 to 29 (8, 17 to 20)', 'lies': 'lies (9)',
          'is hit': 'tiles 30 to 35 (4)', 'chants': 'pose 5', 'chants on': 'stands (2)'}
KEY = (1, 2, 3)                                               # the colour the readers paint where a figure shows the ground
EXITS = ('door', 'locked door', 'way', 'back', 'world', 'scene', 'air')
#: the worlds are rows of the table maps behind the 512 map numbers: the game's number of a world, its file, what we call it (the game writes no name)
WORLDS = ((0, 'world-floating-continent', 'The floating continent'), (2, 'world-below-flooded', 'The world below, under the flood'), (3, 'world-below', 'The world below'), (4, 'world-under-the-sea', 'Under the sea'))
SET_DOWN = {0: (88, 67)}                                       # the summit north of Nepto's lake: the road (map 92) lets one out onto a square that is closed on foot; one steps up from it to the dragon's nest. Open in the module
BY = {4: 6}                                                   # how one travels there: under the sea nobody walks, only the Nautilus goes
FOOT = {4: (32, 222)}                                          # the one square of it that is open on foot, because a map needs one to begin on; nothing leads there
#: what one travels in: name, the program's number of the way to travel (the byte at 42), pictures, flying, and what the table `vehicles` says. The names are the ones the game's people use. The seventh, the Invincible, is a place one goes about in and is not built
VEHICLES = (('Chocobo', 1, 'chocobo', False, {'gets_in': 2, 'gets_out': 1, 'waits': 0}), ('Canoe', 2, 'canoe', False, {'gets_in': 1, 'gets_out': 0, 'enters': 1}),
            ('Enterprise', 3, 'ship', False, {'gets_in': 0, 'gets_out': 0, 'enters': 1, 'becomes': 3, 'looks': 3}), ('Enterprise, flying', 4, 'enterprise', True, {'gets_in': 0, 'gets_out': 1, 'becomes': 2, 'looks': 2}),
            ("Cid's airship", 5, 'cid', True, {'gets_in': 2, 'gets_out': 1, 'looks': 2}), ('Nautilus', 6, 'nautilus', True, {'gets_in': 2, 'gets_out': 1, 'looks': 2}))
FLIES = 1 << 3 | 1 << 4 | 1 << 5; NAUTILUS = 5                 # rows of the table
PLAN = """The recipe of the module `ff3-famicom` (source: Final Fantasy III, Famicom, Japan; rows keep the game's numbers, the lead of data/ff3_concord.json)

  tables/monsters, items, magic, spells, jobs, levels, growth, formations, encounters, shops, start     the game's tables (data/ff3_nes.json), with the names
  tables/maps            all 512 map numbers and, as rows 512 to 515, the four worlds: place, file in maps/, song, battles by chance; the place and map of the remake
  tables/people, events, exits, chests      what stands on each map (tools/ff3_nes_media.py); a scene is one of the 256 lists of commands
  tables/vehicles, vehicle_squares  chocobo, canoe, the Enterprise as ship and flying, Cid's airship, the Nautilus; what each square of a world lets pass, land and dive
  tables/world_squares, world_regions      what each square of a world lets pass, whether battles come there and before which ground; the row of encounters of each part
  tables/scripts         the 256 scenes, command for command, as the game writes them (numbers only)
  tables/texts           the 1,712 texts, Japanese, and English from the fan translation when it is there;  tables/songs: the 65 songs
  tables/figures, characters      the party's figure for each of the 22 jobs, and the four who set out
  tables/bag, starting_bag        the bag the format's provider items reads
  maps/, tilesets/       each map of the 58 places on a sheet of its 128 squares, each dot doubled to squares of 32 (the field walks 32); walls by the program's own rule of a step; the four worlds, 256 by 256, the same way
  monsters/, figures/, backdrops/, music/     the game's pictures and its songs as MIDI

Not in the module yet: what gives one a vehicle (the cheat Vehicles calls them), the Invincible, scenes turned into the module's own form, songs with sound, the two heights of a map (bridges), battles' shows."""


def clean(text):
    """A name as the game writes it, without the signs in front of it and the room it is padded with."""
    return re.sub(r'<[^>]*>', '', text or '').replace('\u3000', ' ').strip()


def rgba(rgb, key=None):
    out = bytearray()
    for i in range(0, len(rgb), 3): c = rgb[i:i + 3]; out += c + (b'\0' if key and tuple(c) == key else b'\xff')
    return bytes(out)


def twice(w, h, pixels):
    """(2w, 2h, RGBA) with every dot doubled: FFSeraph's field walks squares of 32 dots, and the Famicom's are 16."""
    out = bytearray()
    for y in range(h):
        line = b''.join(pixels[4 * (y * w + x):4 * (y * w + x) + 4] * 2 for x in range(w)); out += line + line
    return 2 * w, 2 * h, bytes(out)


class Builder:
    def __init__(self, rom, english=None):
        import ff3_nes, ff3_nes_media, ff3_concord, ff3_editions
        self.r = ff3_nes.Rom(rom); self.en = ff3_nes.english(rom, english) if english else None; self.m = ff3_nes_media.Maps(self.r); self.s = ff3_nes.Scripts(self.r)
        self.c = ff3_concord.Concord(); self.places = {n: code for code, ms in ff3_editions.PLACES.items() for n in ms}; self.id = 'ff3-famicom'; self.names = {}; self.path = rom
        self.source = lambda where: {**EDITION, 'from': where}; self.lists = ff3_nes.BOOK['lists']

    def remake(self, what, n, text=False):
        v = self.c.to(what, n, 'nds-usa'); return (str(v[0]) if v else '') if text else (v[0] if v else -1)

    def said(self, i): return self.r.text(i) or ''
    def english(self, i): return (self.r.english(self.en, i) or '') if self.en else ''          # nothing where a translation left the Japanese in place
    def name(self, what, i): return clean(self.said(self.lists[what][0] + i)), clean(self.english(self.lists[what][0] + i))

    def table(self, name, columns, rows, where):
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k in kinds: continue
            v = [row[k] for row in rows]; kinds[k] = 'list:' + kind([x for one in v for x in one]) if isinstance(v[0], list) else kind(v)
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    @functools.cached_property
    def faces(self):
        """{figure: its walk} of everybody on the maps who is seen: in the colours of the first map that has them."""
        m = self.m; first = {}; out = {}
        for n in range(512):
            for who, _x, _y, look in m.people(n >> 8, n & 255) if self.built(n) else (): first.setdefault(m.figure_of(n >> 8, who), (n, look))
        self.unseen = 0
        for g, (n, look) in sorted(first.items()):
            two = m.figure_colours(n >> 8, n & 255); walk = self.walks(g, [two[look >> 3 & 1], two[look >> 2 & 1]])
            if module_pictures.empty(walk['down']): self.unseen += 1; continue          # who is there and not seen
            walk = {k: v for k, v in walk.items() if not module_pictures.empty(v)}; walk.setdefault('up', walk['down']); walk.setdefault('left', walk['down']); out[g] = walk
        return out

    def speaks(self, G, who):
        """[(who speaks, a page)] of what a person says in a new game: the lines and messages of the scene their record chooses with no flag set, up to its first step or fight. Keepers (E0 on) have no line."""
        record = self.s.person(G, who) if who < 0xE0 else None; out = []
        scene = self.s.scene(next((a for on, _off, a in record[0] if not on), -1))[0] if record and any(not on for on, _off, _a in record[0]) else None
        for command, n in scene or ():
            if command < 0xD0 or command == 0xF7: break
            i = (768 if G else 512) + record[1][n] if command == 0xF0 and n < len(record[1]) else n if command == 0xF1 else None
            for page in re.split(r'/\s*/', self.english(i) or self.said(i)) if i is not None else ():
                page = re.sub(r'\s+', ' ', re.sub('\u2025+', '...', re.sub(r'<[^>]*>', '', page.replace('<0C>', '...').replace('/', ' ')).replace('\u3000', ' '))).strip(); name = re.match(r"([A-Z][\w.' ]{0,14}): ?(.+)$", page)
                if page: out.append((name[1], name[2]) if name else ('', page))
        return out

    def named(self, what, titles):
        if what not in self.names: taken = set(); self.names[what] = [slug(t, i, taken) for i, t in enumerate(titles)]
        return self.names[what]

    def row(self, *tables_and_i):
        *tables, i = tables_and_i; out = {}
        for t in tables: out.update({k: (list(v) if isinstance(v, (list, tuple)) else v) for k, v in self.r.row(t, i).items()})
        return out

    def built(self, n):
        """Whether a map number is one of the 58 places' and can be drawn."""
        if n not in self.places: return False
        try: self.m.layout(self.m.layout_number(n >> 8, n & 255)); return True
        except Exception: return False

    def tables(self):
        import ff3_nes_media
        r, m, s = self.r, self.m, self.s; T = {}; two = {'name': 'text', 'name_en': 'text'}
        def named(what, i): a, b = self.name(what, i); return {'name': a, 'name_en': b}
        rows = [{**named('monsters', i), **self.row('monsters', 'gil', i), 'exp': r.row('exp', r.row('exp_rows', i)['row'])['exp'], 'remake': self.remake('monsters', i)} for i in range(231)]
        files = self.named('monsters', [x['name_en'] for x in rows])
        for i, row in enumerate(rows): row['picture'] = files[i] + '.png'
        T['monsters'] = self.table('monsters', {**two, 'picture': 'text', 'remake': 'i32'}, rows, 'monsters, gil and exp (through exp_rows) of data/ff3_nes.json; remake: the monster of the 3D remake (data/ff3_concord.json)')
        blank = {k: 0 for k in r.row('equipment', 0)}
        T['items'] = self.table('items', {**two, 'remake': 'i32'}, [{**named('items', i), 'kind': 0 if i < 87 else 1 if i < 152 else 2, 'price': r.row('prices', i)['gil'], **(self.row('equipment', i) if i < 152 else blank), 'remake': self.remake('items', i)} for i in range(200)],
                                'items 0 to 199: 0 to 86 weapons (kind 0), 88 to 151 worn (1), 152 to 199 things (2); price from prices, the rest from equipment (zeros for things)')
        T['magic'] = self.table('magic', {**two, 'remake': 'i32'}, [{**named('items', 200 + i), 'level': 8 - i // 7, 'price': r.row('prices', 200 + i)['gil'], **self.row('spells', i), 'remake': self.remake('magic', i)} for i in range(56)],
                                'the 56 spells one buys: items 200 to 255, seven a level, the highest first; their rows of spells')
        T['spells'] = self.table('spells', {}, [self.row('spells', i) for i in range(r.count('spells'))], 'all 115 rows of spells: the 56 one buys, then what things and monsters do')
        jobs = [{**named('jobs', i), **self.row('jobs', 'job_battle', 'job_commands', i), 'figure': i, 'remake': self.remake('jobs', i)} for i in range(22)]
        T['jobs'] = self.table('jobs', {**two, 'figure': 'ref:figures', 'remake': 'i32'}, jobs, 'jobs, job_battle and job_commands; figure: the party walks as the job of the one in front')
        T['levels'] = self.table('levels', {}, [self.row('levels', i) for i in range(98)], 'experience for the next level')
        T['growth'] = self.table('growth', {}, [{'job': i // 98, 'level': i % 98 + 2, **self.row('growth', i)} for i in range(r.count('growth'))], 'what a level gives each job: 98 rows a job')
        rows = []
        for f in range(512):
            w = r.row('formations', f); kinds = r.row('groups', w['group'])['monsters']; each = r.row('numbers', w['numbers'] & 63)['of_each']
            rows.append({'group': w['group'], 'numbers': w['numbers'] & 63, 'boss': w['numbers'] >> 6 & 1, 'no_flight': w['numbers'] >> 7, 'monsters': [k for k in kinds if k != 255],
                         'least': [v >> 4 for k, v in zip(kinds, each) if k != 255], 'most': [v & 15 for k, v in zip(kinds, each) if k != 255], 'remake': self.remake('formations', f)})
        T['formations'] = self.table('formations', {'monsters': 'list:ref:monsters', 'least': 'list:u8', 'most': 'list:u8', 'remake': 'i32'}, rows,
                                     'formations with their group of monsters and how many of each; remake: a row of monster_party_table, or 1000 higher of event_monster_party_table')
        T['encounters'] = self.table('encounters', {'formations': 'list:u8'}, [{'formations': list(r.row('encounters', i)['formations'])} for i in range(256)],
                                     'eight formations of a place, drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64; 256 higher on the maps of the second group')
        shops = {}
        for n in range(512):
            for who, *_ in (m.people(n >> 8, n & 255) if self.built(n) else ()):
                sh = s.shop(n >> 8, who) if 0xE3 <= who < 0xFC else None
                if sh: shops[256 * (n >> 8) + who] = sh
        T['shops'] = self.table('shops', {'goods': 'list:u8', 'remake': 'text'}, [{'person': k, 'kind': v[0] - 7, 'goods': list(v[1]), 'remake': ''} for k, v in sorted(shops.items())],
                                'a shop is the person who keeps it (256 higher in the second group of maps); kind 0 weapons, 1 worn, 2 things, 3 magic; goods: items (200 and more: magic)')
        T['start'] = self.table('start', {}, [self.row('start', 0)], 'what a new game begins with, as the cartridge writes it (data/ff3_nes.json, table start)')
        # figures and the four who set out
        fig = self.named('figures', [j['name_en'] or 'job %d' % i for i, j in enumerate(jobs)] + ['toad', 'tiny'] + ['%s %d' % (jobs[0]['name_en'] or 'job 0', k) for k in (2, 3, 4)])
        T['figures'] = self.table('figures', *module_pictures.table(fig + ['unnamed-%d' % g for g in self.faces] + [s for _n, _f, s in self.crafts]),
                                  'the party\'s figure: 0 to 21 the job of the one in front, 22 a toad, 23 tiny, 24 to 26 the first job in the second to fourth place; sheets as Dimensions lays its own out (tools/module_pictures.py); the step up and down is the pose turned over; each dot doubled')
        T['characters'] = self.table('characters', {'name': 'text', 'figure': 'ref:figures', 'job': 'ref:jobs'}, [{'name': '', 'figure': 0 if i == 0 else 23 + i, 'job': 0} for i in range(4)],
                                     'the four who set out: the player names them; all begin in the first job')
        # maps and what stands on them
        taken = set(); rows = []; lead_place = {}
        for n in range(512):
            h = m.header(n >> 8, n & 255); a, b = (clean(self.said(256 + h['name'])), clean(self.english(256 + h['name']))) if h['name'] != 255 else ('', '')
            if a and n in self.places: lead_place.setdefault(self.places[n], (a, b))
            rows.append([n, h, a, b])
        out = []
        for n, h, a, b in rows:
            if not a and n in self.places: a, b = lead_place.get(self.places[n], ('', ''))
            ok = self.built(n)
            out.append({'name': a, 'name_en': b, 'title': b or a, 'map': slug('%s %d' % (b or 'unnamed', n), n, taken) if ok else '', 'song': h['song'], 'x': h['x'], 'y': h['y'], 'squares': h['tiles'],
                        'layout': m.layout_number(n >> 8, n & 255), 'encounters': r.row('map_rows', n)['encounters'], 'rate': r.row('map_rates', n)['of_256'], 'ground': r.row('map_battles', n)['ground'] & 31,
                        'place': self.places.get(n, ''), 'remake': self.remake('maps', n, True)})
        for w, file, title in WORLDS:
            x, y = m.comes_out(0, 114) if not w else ff3_nes_media.BELOW
            out.append({'name': '', 'name_en': '', 'title': title, 'map': file, 'song': m.world_song(w, BY.get(w, 0)), 'x': x, 'y': y, 'squares': -1, 'layout': -1, 'encounters': -1, 'rate': r.row('rates', {0: 0, 2: 3, 3: 4, 4: 8}[w])['of_256'], 'ground': -1, 'place': '', 'remake': ''})
        at_world = {w: 512 + i for i, (w, _f, _t) in enumerate(WORLDS)}; found = m.found((0, 3, 4, 2))
        def outside(n):                                       # the world a map lies in: the one that one comes to it from; below it is the dry one where nothing tells
            while n in found:
                n = found[n]
                if isinstance(n, str): return at_world[int(n[-1])]
            return at_world[3 if n >> 8 else 0]
        T['maps'] = self.table('maps', {**two, 'title': 'text', 'map': 'text', 'place': 'text', 'remake': 'text'}, out,
                               'the headers of all 512 map numbers, then the worlds: 512 the floating continent, 513 the world below while it is flooded, 514 dry, 515 under the sea (titles ours, the game has none; song: on foot, under the sea that of the craft, 3B:A027; encounters -1: see world_regions; ground -1: see world_squares); map: its file in maps/ (the maps of the 58 places); name: the place as the game shows it (of the place where the map itself shows none); x, y: where one enters; '
                               'rate: of 256 a step, encounters: its row; place and remake: the place and the map of the 3D remake')
        P, V, X, C = [], [], [], []; talk = module_people.Talk(); at = {g: len(fig) + i for i, g in enumerate(self.faces)}; seen = r.b[0x1600:0x1640]
        def way(n, x, y, kind, to, arrive=None, way=0, there=1, wide=1, high=1, by=0, rides=0): a = arrive or (out[to]['x'], out[to]['y']); X.append({'map': n, 'x': x, 'y': y, 'wide': wide, 'high': high, 'kind': EXITS.index(kind), 'to_map': to, 'to_x': a[0], 'to_y': a[1], 'way': way, 'there': there, 'by': by, 'rides': rides})
        def led(n, x, y, event):
            """The ways that the scenes of an event lead: the scene chosen with no flag set is there in a new game, what the others lead to is not."""
            G, w = (n >> 8, None) if n < 512 else (int(n > 512), WORLDS[n - 512][0]); record = s.event(event) or []; new = next((a for on, _off, a in record if not on), None); seen_ = set()
            for a in [new] * (new is not None) + [a for _on, _off, a in record]:
                to = m.after(a, G, w)
                if to is None or to in seen_: continue
                seen_.add(to); there = int(a == new)
                if to[0] == 'map': way(n, x, y, 'scene', to[1], there=there) if self.built(to[1]) else None
                else: way(n, x, y, 'scene', outside(n) if w is None else n, to[1], 2, there)
        for n in range(512):
            if not out[n]['map']: continue
            G, k = n >> 8, n & 255
            walls = self.walls(n); free = lambda x, y: 0 <= x < 32 and 0 <= y < 32 and walls[y][x] == '.'
            for who, x, y, look in m.people(G, k):
                step, rest = m.pace(G, who); figure = m.figure_of(G, who)
                P.append({'map': n, 'person': 256 * G + who, 'x': x, 'y': y, 'facing': (1, 0, 2, 3)[look & 3], 'moves': 1 - (look >> 7), 'treads': look >> 6 & 1, 'pace': 6 * (step + 1), 'pause': 6 * (rest + 1), 'over': module_people.behind(free, x, y),
                          'there': int(seen[32 * G + (who >> 3)] >> (who & 7) & 1 and (x, y) != (0, 0)), 'look': look, 'drawn_as': figure, 'figure': at.get(figure), 'says': talk.of(self.speaks(G, who)), 'shop': int(256 * G + who in shops)})
            chests = {(x, y): (chest, what, value, battle) for x, y, _w, chest, what, value, battle in m.holds(G, k)}
            for x, y, _sq, what, number in m.marks(G, k):
                if what == 'event': V.append({'map': n, 'x': x, 'y': y, 'event': number}); led(n, x, y, number)
                elif what == 'world': way(n, x, y, 'world', outside(n), m.comes_out(G, k), 2)
                elif what == 'back': way(n, x, y, 'back', -1, (0, 0), 1)
                elif what in EXITS: way(n, x, y, what, 256 * G + number)
                elif (x, y) in chests:
                    chest, kind_, value, battle = chests[x, y]
                    C.append({'map': n, 'x': x, 'y': y, 'mark': 256 * G + chest, 'number': -1 if kind_ == 'gil' else value, 'count': 20 if kind_ != 'gil' and 79 <= value <= 86 else 1, 'gil': value if kind_ == 'gil' else 0, 'opened': 0 if what == 'hidden' else 0x7D + 1, 'hidden': int(what == 'hidden'), 'battle': -1 if battle is None else battle, 'remake': self.remake('chests', 256 * G + chest)})
        for w, _file, _title in WORLDS:
            n = at_world[w]
            for x, y, _sq, what, number in m.world_marks(w):
                if what == 'event': V.append({'map': n, 'x': x, 'y': y, 'event': number}); led(n, x, y, number)
                else: way(n, x, y, 'way', 256 * int(w > 0) + number, by=1 << NAUTILUS if w == 4 else 0)
        ground = m.world(0); sky = [s_ == ff3_nes_media.SKY for s_ in ground]; land = lambda x, y: not sky[256 * (y & 255) + (x & 255)]
        edge = [[sky[256 * y + x] and (land(x - 1, y) or land(x + 1, y) or land(x, y - 1) or land(x, y + 1)) for x in range(256)] for y in range(256)]
        for y in range(256):                                  # in runs: the sky beside the land; whoever comes over it by air goes down
            x = 0
            while x < 256:
                run = 0
                while x + run < 256 and edge[y][x + run]: run += 1
                for to, there in ((3, 1), (2, 0)) if run else (): way(512, x, y, 'air', at_world[to], ff3_nes_media.BELOW, 0, there, run, by=FLIES, rides=1)
                x += run + 1
        for w in (2, 3): way(at_world[w], *ff3_nes_media.ABOVE, 'air', -1, (0, 0), 1, by=FLIES, rides=1)
        crafts = self.crafts; rows = [{'name': name, 'figure': at_craft, 'rests': at_craft + (1 if flies else 0), 'quick': ff3_nes_media.WORLD_PACE[by], 'battles': int(by in (2, 3, 6)), 'song': -1 if by == 2 else m.world_song(3, by), 'waits': 1, 'enters': 0, 'becomes': None, 'looks': 1, 'there': 0, 'map': 512, 'x': 0, 'y': 0, 'travels': by, **says}
                                      for name, by, _pictures, flies, says in VEHICLES for at_craft in (len(fig) + len(self.faces) + [c for c, _f, _p in crafts].index(name),)]
        T['vehicles'] = self.table('vehicles', {'name': 'text', 'figure': 'ref:figures', 'rests': 'ref:figures', 'becomes': 'ref:vehicles', 'map': 'ref:maps', 'song': 'i32'}, rows,
                                   'what one travels in on the worlds; travels: the program\'s number of it (the byte at 42); none is there in a new game, scenes give them; quick: the list at 3E:CD76; song: 3B:A027, of the world below (under the sea the game plays song 9 to it, which the map says and this overrides); battles come by chance to canoe and ship and under the sea, with rates and rows of their own (rates 1, 2, 5, 6 and 8, other_regions 0, 1, 3, 4 and 6; 3D:BC6C, 3D:BCD1), in the air only once bit 0 of 602F is set; not here: the Invincible; ' + module_vehicles.SAYS)
        squares = []
        for w, _f, _t in WORLDS:
            for i, (a, _b) in enumerate(m.world_tiles(w)[2]):
                can = lambda by: a & ff3_nes_media.WORLD_CLOSED[by] != ff3_nes_media.WORLD_CLOSED[by] and not (by == 1 and a & 0x80); foot = can(0) and w != 4; only = lambda bits: sum(bit << k for k, bit in enumerate(bits)) & (1 << NAUTILUS if w == 4 else 0x3F)
                crosses = only([can(by) for _n, by, *_r in VEHICLES]); lands = lambda by: can(by) and not a & ff3_nes_media.WORLD_LANDING[by]
                leaves = only([foot and can(1), foot, foot or can(3), lands(4), lands(5), lands(6)]); dives = 1 << NAUTILUS if (w, i) == (3, ff3_nes_media.DEEP) or w == 4 and not a & 2 else 0
                if crosses or leaves: squares.append({'map': at_world[w], 'tile': i + 1, 'by': crosses, 'out': leaves, 'dives': dives, 'dives_to': (at_world[4] if w == 3 else at_world[3]) if dives else None})
        T['vehicle_squares'] = self.table('vehicle_squares', {'map': 'ref:maps', 'dives_to': 'ref:maps'}, squares,
                                          'by the first byte of what a square does (00500 + 100 a world): who crosses it (3E:C6AB, list 3E:C6CD), where a craft of the air comes down (3E:C7A5, list 3E:C851; the Enterprise onto the sea, where it is a ship again), where one steps ashore (3E:C4FC to C64E), where the Nautilus goes down (3E:C7E0) and comes up (3E:C786); tile: the square + 1; ' + module_vehicles.SAYS_SQUARES)
        T['world_squares'] = self.table('world_squares', {'map': 'ref:maps'}, [{'map': at_world[w], 'square': i, **{k: int(not m.world_closed(w, by)[i]) for by, k in enumerate(('on_foot', 'by_chocobo', 'by_canoe', 'by_ship', 'by_air'))},
                                         'battles': int(not a & 0x80 and a >> 6 & 1), 'ground': b if not a & 0x80 else -1, 'byte_1': a, 'byte_2': b} for w, _f, _t in WORLDS for i, (a, b) in enumerate(m.world_tiles(w)[2])],
                                        'what the 128 squares of each world do (00500 + 100 a world): 1 where one who travels so may step (3E:C6CD); battles: they come by chance there; ground: the row of backdrops behind them (3E:C1A3, 3E:C049); -1: the square leads on')
        T['world_regions'] = self.table('world_regions', {'map': 'ref:maps'}, [{'map': 512, 'x': 32 * (i & 3), 'y': 32 * (i >> 2), 'wide': 32, 'high': 32, 'encounters': r.row('world_regions', i)['encounters']} for i in range(16)]
                                        + [{'map': 513, 'x': 0, 'y': 0, 'wide': 256, 'high': 256, 'encounters': r.row('other_regions', 2)['encounters']}] + [{'map': 514, 'x': 32 * (i & 7), 'y': 32 * (i >> 3), 'wide': 32, 'high': 32, 'encounters': r.row('lower_regions', i)['encounters']} for i in range(64)]
                                        + [{'map': 515, 'x': 0, 'y': 0, 'wide': 256, 'high': 256, 'encounters': r.row('other_regions', 6)['encounters']}],
                                        'the row of encounters by where one walks in a world (3D:BCD1), under the sea by where the craft goes; the continent fills the first 128 by 128 squares of its world, the rest is sky')
        T['talk'] = self.table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what people say in a new game: the lines of the scene their record chooses with no flag set (3C:9319, 3C:92F3), in English where the fan translation is there')
        T['people'] = self.table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P)}, P, 'the people of each map in the columns every module shares (format.md, "People and chests"): person (256 higher in the second group), look: the byte that says how they look at first; drawn_as: their figure in the game; there: in a new game (01600), and not waiting at 0, 0; shop: they keep one')
        T['events'] = self.table('events', {'map': 'ref:maps'}, V, 'squares that begin an event when stepped on: the number of the event, whose conditions choose a scene')
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32'}, X, 'kind 0 a door, 1 a locked door, 2 a way: to_map, where one enters at its x, y; 3 back to where one came from, 4 out to the world at the place the map names; 5 the scene of an event leads there (there 0: only once the story has set a flag); 6 by air: over the sky around the floating continent (3E:C566) down to the world below, and up again to where one left (3E:C966), closed on foot; the module goes down to the dry world, for the flooded one (there 0) dries by a scene; locked doors lead on like the others, for the module has no keys yet; ' + module_ways.SAYS)
        T['chests'] = self.table('chests', {**module_people.kinds(module_people.CHEST_COLUMNS, C), 'battle': 'i32', 'remake': 'i32'}, C, 'chests and things hidden in walls and pots, in the columns every module shares; mark: the number of the chest (256 higher in the second group); an opened chest is square 7D; battle: the formation that guards it, -1 none; remake: the flag of its box there')
        T['scripts'] = self.table('scripts', {'commands': 'list:u8', 'numbers': 'list:i16', 'remake': 'text'},
                                 [{'commands': [c for c, _v in s.scene(i)[0] or []], 'numbers': [-1 if v is None else v for _c, v in s.scene(i)[0] or []], 'remake': self.remake('events', i, True)} for i in range(256)],
                                 'the 256 scenes as the game writes them: commands and the number behind each (-1 none), docs/games/ff3-nes.md; remake: the script of the remake that does the same, `map:number`')
        lists = sorted((a, b, k) for k, (a, b) in self.lists.items() if k != 'jobs')
        T['texts'] = self.table('texts', {'ja': 'text', 'en': 'text', 'list': 'text'}, [{'ja': self.said(i), 'en': self.english(i), 'list': next((k for a, b, k in lists if a <= i < b), '')} for i in range(max(b for _a, b, _k in lists))],
                                'every text by its number; list: story, system, people, items, attacks, monsters, summons, battle; en: the fan translation where the owner has it; signs of the game stand as <hex>')
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text', 'remake': 'i32'}, [{'name': '', 'file': 'unnamed-%d.mid' % i, 'remake': self.remake('songs', i)} for i in range(65)], 'the 65 songs; the game writes no titles; remake: the song of the DS game with the same melody')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': 200, 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [], "a new game's bag is not read out of the table start yet: no row is written, which does not say that the bag is empty")
        return T

    @property
    def crafts(self):
        """[(vehicle, flying, sheet)] of what one travels in: what flies has a second sheet, behind the first, for when it stands on the ground."""
        return [(name, up, name.lower().replace("'", '').replace(',', '').replace(' ', '-') + ('' if up == flies else '-landed')) for name, _by, _p, flies, _s in VEHICLES for up in ((True, False) if flies else (False,))]

    def craft_sheet(self, name, flies):
        cells = [twice(*p) for p in self.m.craft(next(p for n, _by, p, _f, _s in VEHICLES if n == name), flies)]
        return module_pictures.sheet({'down': cells[6], 'down step': cells[7], 'up': cells[4], 'up step': cells[5], 'left': cells[2], 'left step': cells[3]}, battle=False, times=2 if flies else 1)

    # ---- maps
    def walls(self, n):
        """32 lines of walls by the program's rule of a step (3F:E396): closed where a square has height 3 and is not one that acts, and where a chest stands."""
        m = self.m
        if n >= 512:                                          # a world: 256 lines, closed on foot (under the sea: to the craft)
            w = WORLDS[n - 512][0]; shut = [True] * 128 if w in FOOT else m.world_closed(w); down = FOOT.get(w) or SET_DOWN.get(w)
            return [''.join('#' if shut[s] and (x, y) != down else '.' for x, s in enumerate(m.world_row(w, y)[0])) for y in range(256)]
        G, k = n >> 8, n & 255; squares, _end = m.layout(m.layout_number(G, k)); does = m.tiles(m.header(G, k)['tiles'])[2]; out = []
        for y in range(32):
            line = ''
            for x in range(32):
                sq = squares[32 * y + x]; a, b = does[sq]; acts = b >> 4 if a & 0x80 else None
                line += '#' if (acts != 15 and a & 7 == 3 and not 0x60 <= sq < 0x78) or 0x78 <= sq < 0x7E else '.'
            out.append(line)
        return out

    def map_built(self, n, name, tilesets):
        import ff4_psp_media, ff3_nes_media
        m = self.m
        if n >= 512:
            v = WORLDS[n - 512][0]; h = dict(zip('xy', ff3_nes_media.BELOW if v else m.comes_out(0, 114))); squares, side = m.world(v), 256
            w, ht, rgb = m.draw([0] + list(range(128)), 16, m.world_patterns(v), m.world_tiles(v), m.world_palette(v))
        else:
            G, k = n >> 8, n & 255; h = m.header(G, k); (squares, _end), side = m.layout(m.layout_number(G, k)), 32
            w, ht, rgb = m.draw([0] + list(range(128)), 16, m.patterns(G, k), m.tiles(h['tiles']), m.palette(G, k))
        with open(os.path.join(tilesets, name + '-1.png'), 'wb') as f: f.write(ff4_psp_media.png(*twice(w, ht, rgba(rgb))))
        walls = self.walls(n); x0, y0 = h['x'], h['y']; moved = 0
        if not any('.' in line for line in walls): walls = ['.' * side] * side
        if not (0 <= x0 < side and 0 <= y0 < side) or walls[y0][x0] != '.': y0, x0 = min((abs(x - h['x']) + abs(y - h['y']), y, x) for y in range(side) for x in range(side) if walls[y][x] == '.')[1:]; moved = 1
        around = {'round': 'xy'} if n >= 512 else {}         # a world has no edge: one comes in again on the other side (its places are bytes)
        return {'map': name, **around, 'size': [side, side], 'dots': 32, 'sheets': [name + '-1'], 'layers': [{'under': True, **around, 'tiles': [[(squares[side * y + x] & 127) + 1 for x in range(side)] for y in range(side)]}],
                'walls': walls, 'start': {'x': x0, 'y': y0, 'facing': 'up'}}, moved

    def walks(self, g, rows):
        """{cell of a character's sheet: picture} of figure g: it looks down in pose 0, up in 1, to the left in 2 and, in step, 3; up and down it steps by the pose turned over, each dot doubled."""
        w, h, rgb = self.m.figure_picture(g, rows, poses=(0, 4, 1, 5, 2, 3), ground=KEY); w, h, dots = twice(w, h, rgba(rgb, KEY)); cell = lambda k: module_pictures.cut((w, h, dots), 32 * k, 0, 32, 32)
        return {'down': cell(0), 'down step': cell(1), 'up': cell(2), 'up step': cell(3), 'left': cell(4), 'left step': cell(5)}

    def character(self, figure):
        """The sheet of one of the party (module_pictures.py): the walk, and the poses of its job in battle for the 22 jobs and the first job in the other three places."""
        m = self.m; g = figure if figure < 24 else 0; poses = self.walks(g, m.party_colours(figure if figure < 24 else figure - 1))
        if g < 22:
            for cell, name in FIGHTS.items():
                w, h, rgb = m.battle_figure(g, name, figure - 23 if figure > 23 else 0, KEY); poses[cell] = twice(w, h, rgba(rgb, KEY))
        return module_pictures.sheet(poses)

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy III (Famicom)', 'author': 'built by tools/ff3_module.py from the owner\'s own files', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)], 'ruleset': RULESET, 'cheats': {'everything': True, 'party': False}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0, 1, 2, 3], **({'map': start} if start else {})}}

    def write(self, out, only):
        import ff3_nes_sound, ff4_psp_media, module_check
        m = self.m; made = {}; d = lambda *p: os.path.join(out, *p); png = ff4_psp_media.png
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            made['maps'] = made['worlds'] = made['squares closed'] = made['entries moved'] = 0
            for n, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one, moved = self.map_built(n, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                if n >= 512: made['worlds'] += 1; continue
                made['maps'] += 1; made['squares closed'] += sum(line.count('#') for line in one['walls']); made['entries moved'] += moved
            begin = T['maps']['rows'][START]['map'] or None
        else:
            for row in T['maps']['rows']: row['map'] = ''
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(self.names['figures']):
                module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy III as a game module, built from your own Famicom cartridge' + (' and your copy of its fan translation' if self.en else '') + '.\nIt is your game: keep it on your machine and give it to nobody.\n')
            made['tables'] = len(T)
        if 'monsters' in only:
            made['monsters'] = 0
            for i, n in enumerate(self.names['monsters']):
                try: w, h, rgb = m.monster_picture(i)
                except Exception: continue
                with open(os.path.join(folder('monsters'), n + '.png'), 'wb') as f: f.write(png(w, h, rgba(rgb, tuple(rgb[:3])))); made['monsters'] += 1
        if 'figures' in only or 'tables' in only:                                 # the tables name them
            made['figures'] = len(self.names['figures']) + len(self.faces); made['figures without a picture'] = self.unseen
            for g, walk in self.faces.items(): module_pictures.write(os.path.join(folder('figures'), 'unnamed-%d.png' % g), module_pictures.sheet(walk, battle=False))
            for name, up, sheet in self.crafts: module_pictures.write(os.path.join(folder('figures'), sheet + '.png'), self.craft_sheet(name, up))
        if 'backdrops' in only:
            made['backdrops'] = 0
            for g in sorted({row['ground'] for row in T['maps']['rows'] if row['map'] and row['ground'] >= 0} | {row['ground'] for row in T['world_squares']['rows'] if row['battles']}):
                try: w, h, rgb = m.ground_picture(g)
                except Exception: continue
                with open(os.path.join(folder('backdrops'), 'unnamed-%d.png' % g), 'wb') as f: f.write(png(w, h, rgba(rgb))); made['backdrops'] += 1
        if 'music' in only:
            made['music'] = 0; sound = ff3_nes_sound.Sound(self.path)
            for i in range(65):
                try: pl = ff3_nes_sound.player(sound, i); pl.run(rounds=2); b = ff3_nes_sound.midi(pl.events, pl.ticks, [v.kind for v in pl.v])
                except Exception: continue
                with open(os.path.join(folder('music'), 'unnamed-%d.mid' % i), 'wb') as f: f.write(b); made['music'] += 1
        if 'tables' in only:
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, begin if begin and os.path.isfile(d('maps', begin + '.json')) else None), f, ensure_ascii=False, indent=1)
            _m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(_m))   # the card FFSeraph reads
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return made


def check(rom, english=None):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    from collections import Counter
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom, english); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        card = os.path.isfile(os.path.join(out, 'ffseraph-game.txt')); walls = {}; stand = Counter()
        for n, row in enumerate(tables['maps']['rows']):
            if row['map']:
                with open(os.path.join(out, 'maps', row['map'] + '.json'), encoding='utf-8') as f: walls[n] = json.load(f)['walls']
        for name in ('people', 'exits', 'chests', 'events'):
            for x in tables[name]['rows']:
                if x['map'] < 512: stand[name] += 1; stand[name + ' free'] += walls[x['map']][x['y']][x['x']] == '.'
        free = lambda n, x, y: 0 <= x < 32 and 0 <= y < 32 and walls[n][y][x] == '.'; talk = [0, 0]     # a witness the walls were not made from: people stand where one can speak to them
        for x in tables['people']['rows']:
            if (x['x'], x['y']) == (0, 0): continue               # waiting off the stage until a scene calls them
            talk[1] += 1; talk[0] += any(free(x['map'], x['x'] + k * dx, x['y'] + k * dy) for k in (0, 1, 2) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        reach = [0, 0]                                             # the walls agree with the program's own walk: from the entry one comes to the doors it finds
        for n in (n for n in walls if n < 512):
            seen, todo = set(), [(tables['maps']['rows'][n]['x'], tables['maps']['rows'][n]['y'])]
            while todo:
                x, y = todo.pop()
                if (x, y) in seen or not (0 <= x < 32 and 0 <= y < 32) or walls[n][y][x] != '.': continue
                seen.add((x, y)); todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
            for k in b.m.reached(n >> 8, n & 255)[1]:
                if k[3] in ('door', 'locked door', 'way'): reach[1] += 1; reach[0] += (k[0], k[1]) in seen
        judged = module_pictures.judged(out, len(b.names['figures'])); remake = {k: sum(1 for row in tables[k]['rows'] if row['remake'] not in (-1, '')) for k in ('monsters', 'items', 'magic', 'jobs', 'formations', 'maps', 'chests', 'songs', 'scripts')}
        names = b.names['monsters']; english_there = sum(bool(row['en']) for row in tables['texts']['rows'])
        out_ = [(x['to_map'], x['to_x'], x['to_y']) for x in tables['exits']['rows'] if x['way'] == 2]; dry = [walls[n][y][x] == '.' for n, x, y in out_]          # a witness the worlds' walls were not made from: where the game sets one down on foot
        into = [walls[x['map']][x['y']][x['x']] == '.' for x in tables['exits']['rows'] if 512 <= x['map'] < 515 and x['kind'] == EXITS.index('way')]; regions = Counter()
        for x in tables['world_regions']['rows']: regions[x['map']] += x['wide'] * x['high']
        ride = {(x['map'], x['tile']): x for x in tables['vehicle_squares']['rows']}; ground = {}; m_ = b.m; travel = Counter(); air = {}
        for n in range(512, 516): ground[n] = m_.world(WORLDS[n - 512][0])
        for n in range(512, 516):                                 # witnesses: what the program lets fly may come down only where one can stand; what rises from the ground of the sea rises into the sea; the caves under it lie where the Nautilus goes
            for i, sq in enumerate(ground[n]):
                x = ride.get((n, sq + 1), {'by': 0, 'out': 0, 'dives': 0}); travel['lands'] += x['out'] >> 4 & 1; travel['lands on foot'] += x['out'] >> 4 & 1 and walls[n][i >> 8][i & 255] == '.'
                if n == 515 and x['dives']: travel['rises'] += 1; travel['rises in the sea'] += ride[514, ground[514][i] + 1]['by'] >> 2 & 1
        caves = [ride[515, ground[515][256 * x['y'] + x['x']] + 1]['by'] >> NAUTILUS & 1 and x['by'] == 1 << NAUTILUS for x in tables['exits']['rows'] if x['map'] == 515]
        import module_vehicles; far = module_vehicles.Vehicles(out); reached = len(far.ways.atlas()[0]), len(far.far())
    share = made['squares closed'] / (1024 * made['maps'])
    return [('the checker of the format reads the module and finds nothing wrong; the card FFSeraph reads is written', card, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', (T['monsters'], T['items'], T['magic'], T['jobs'], T['formations'], T['maps'], T['texts'], T['songs'], T['figures'], T['characters'], T['scripts'], T['bag'], T['starting_bag']) == (231, 200, 56, 22, 512, 516, 1712, 65, 131, 4, 256, 1, 0)
             and T['people'] > 1000 and T['chests'] > 380 and T['exits'] > 1000, T),
            ('rows that name their partner in the 3D remake, as the concordance has them', remake['monsters'] == 226 and remake['items'] == 193 and remake['magic'] == 56 and remake['jobs'] == 22 and remake['maps'] > 340 and remake['chests'] > 300, remake),
            ('every monster has a file name of its own; texts in English where the translation is there', len(set(names)) == 231 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names) and (english is None or english_there > 1500), (len(set(names)), english_there)),
            ('maps built with walls by the rule of a step: people stand on a free square, beside one or behind a counter; from the entry one walks to the doors the program\'s own walk reaches; chests are closed, events and exits free',
             made['maps'] > 390 and 0.2 < share < 0.95 and talk[0] > 0.98 * talk[1] and reach[0] > 0.9 * reach[1] and stand['chests free'] == 0 and stand['events free'] == stand['events'] and stand['exits free'] == stand['exits'],
             {'maps': made['maps'], 'closed': round(share, 3), 'people one can speak to': tuple(talk), 'doors reached': tuple(reach), 'entries moved': made['entries moved']}),
            ('the four worlds: every way in from a world above the water lies on a square open on foot, and every place where the game lets one out into a world is one to stand on', len(out_) > 60 and all(dry) and len(into) == 139 and all(into) and regions[514] == 65536 and made['worlds'] == 4,
             {'ways in': len(into), 'places one is let out at': len(set(out_)), 'on a free square': len({p for p, d in zip(out_, dry) if d}), 'worlds': made['worlds']}),
            ('what one travels in: six vehicles with the program\'s own lists of what each crosses; a craft of the air comes down only on squares open on foot, the Nautilus rises only into the sea, the four ways under the sea lie where it goes',
             T['vehicles'] == 6 and travel['lands'] == travel['lands on foot'] > 3000 and travel['rises'] == travel['rises in the sea'] == 48438 and len(caves) == 4 and all(caves) and reached[1] > 4 * reached[0], {**travel, 'maps reached on foot': reached[0], 'with every vehicle': reached[1]}),
            ('the sheets of the members are laid out as Dimensions\' own, every cell of walk and battle filled, and nobody stands in a stride', judged.get('sheets', 0) == judged.get('laid out as Dimensions\'') == judged.get('with every cell of walk and battle') and judged.get('feet further apart in the step to the side', 0) >= judged['sheets'] - 2, judged)]


def find(root, patterns):
    for p in patterns:
        hits = sorted(glob.glob(os.path.join(root, 'Analysis', 'ff3', 'nes', p)))
        if hits: return hits[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--nes', help='the Japanese Famicom cartridge (.nes)'); ap.add_argument('--english', help='the fan translation: the translated .nes, or its patch (.ips, .zip)')
    ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    ap.add_argument('--modules', help='instead of --out: the folder that holds your modules (such as FFSeraph-modules-test/modules); the module is written into its own folder there')
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.modules and not a.out: a.out = os.path.join(a.modules, 'ff3-famicom')
    if a.plan: print(PLAN); return 0
    rom = a.nes or (find(a.root, ('*Japan*.nes',)) if a.root else None); english = a.english or (find(a.root, ('*.zip', '*.ips', '*T-Eng*.nes')) if a.root else None)
    if not rom: ap.error('the Japanese cartridge is needed: --nes or --root')
    if a.check:
        bad = 0
        for what, ok, said in check(rom, english): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/ff3-famicom or --modules DIR/modules is needed (outside every repository), or --plan, or --check')
    full = os.path.abspath(a.out); p = full
    while p != os.path.dirname(p):
        if os.path.isdir(os.path.join(p, '.git')): ap.error('--out lies inside a repository (%s): a module is the owner\'s game and is built outside every repository' % p)
        p = os.path.dirname(p)
    made = Builder(rom, english).write(full, tuple(x for x in a.only.split(',') if x))
    for k, v in made.items(): print('%-16s %s' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (a.out, a.out))
    return 0


if __name__ == '__main__': sys.exit(main())
