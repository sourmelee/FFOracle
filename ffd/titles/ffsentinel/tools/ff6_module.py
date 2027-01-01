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
import module_pictures, module_people, module_ways
FRONT = '.123'
#: cell of a character's sheet: pose of the table at C0/CD6C. The walk: of each three the middle one stands [HIGH: looked at]. FIGHTS: the cartridge's own program, run on the bench, waits in C,
#: walks in 6, 7, 8, strikes with D and then 6, casts and uses with F, falls to 9 and back in its leaps [HIGH]; A, B, E, 10, 11 by sight [MEDIUM]. FIELD by sight
WALK = {'down': 1, 'down step': 0, 'down other step': 2, 'up': 4, 'up step': 3, 'up other step': 5, 'left': 7, 'left step': 6, 'left other step': 8}
FIELD = {'fallen forward': 0x12, 'eyes shut': 0x13, 'waves': 0x1A, 'waves wide': 0x19}
FIGHTS = {'waits': 0x0C, 'guards': 0x0A, 'strides': 6, 'strikes': 0x0D, 'kneels': 9, 'is hit': 0x0B, 'chants': 0x10, 'chants on': 0x11, 'arm raised': 0x0E, 'cheers': 0x0F, 'walks on': 8}

EDITION = {'game': 'ff6', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'tilesets', 'maps', 'music')
START = 20                                                    # the map a test begins on: Narshe
#: the two worlds one walks on: file, title (ours: the game shows none), song on foot (EE/838B: 6 and 79; 25 and 76 once flag 1B8 is set), and where a test may begin: before Narshe's gate; before the house on the lonely island.
#: World 2, the trench, is a ride: its tiles have no rules (EE/9B0B holds two worlds) and nobody walks there, so it has no file
WORLDS = {0: ('world-of-balance', 'World of Balance', 6, (84, 34)), 1: ('world-of-ruin', 'World of Ruin', 79, (76, 241))}
OPENING = 0xA5E29                                             # the script a new game begins with (CA/0003); the flags it sets are set in the module
PARTY = 14                                                    # the first fourteen characters are the ones who join for good
SCRIPTS = 0xA0000
PRESENT = 0xA03C42                                            # 128 bytes, 703C42 of the file: the flags of people in a new game; the cartridge's C0/E0A0, which C0/522A copies to 1EE0 (flag 0x300 on)
#: a person who shows a loop of pictures (byte 8, bits 5 to 7): the first pose, C0/5831; how many follow by bits 0 and 1 of that byte (1: the same one turned over), C0/58E4
LOOPS = {1: 0x00, 2: 0x32, 3: 0x28}
CHEST, CHEST_OPEN = 0x13, 0x12                                # the tile of the first plane that stands for a chest, and what it becomes: C0/1623 when a map is loaded, C0/4CE4 when it is opened
#: the signs of a dialogue that are drawn: by sight of the lines they stand in [MEDIUM]; every other sign waits, moves the text or shows a face
SIGNS = {'<244>': '\u2014', '<25e>': "'", '<25f>': '"', '<260>': '\u266a', '<246>': '\u2191', '<247>': '\u2192', '<248>': '\u2193', '<249>': '\u2190'}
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
  tables/world_tiles     what each of the 256 tiles of a world lets pass, whether battles come there and before which ground
  tables/people, triggers, exits, chests     what stands on each map (tools/ff6_script.py); an event is its place in the script area
  tables/talk            what people say in a new game, page by page; people and chests in the columns every module shares (docs/modules/format.md)
  tables/texts           the 3,262 dialogues;  tables/songs: the 85 songs
  maps/, tilesets/       the World of Balance and the World of Ruin, 256 by 256, walls by the program's own rule on foot; every half of a map's three planes in the game's order with its colour mixing, on sheets of its own squares, each dot doubled; walls, and who stands before what, from the tile properties
  monsters/, faces/, figures/, music/     the game's pictures and its songs as MIDI

Not in the module yet: battle grounds, chocobos, ships of the air and the trench, worlds that go round at their edges, layer 3, scenes (the scripts themselves), songs with sound, Android's look."""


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
        self.worn = {}; self.figures = module_pictures.table(people)[1]
        T['characters'] = self.table('characters', {'name': 'text', 'face': 'text', 'figure': 'ref:figures', 'record': 'ref:party_records'},
                                     [{'name': T['party_records']['rows'][i]['name'], 'face': n + '.png', 'figure': i, 'record': i, 'lead': i} for i, n in enumerate(people)], 'the fourteen who join for good: the first records, portraits and field sprites')
        taken = set(); rows = []
        for m in range(s.maps):
            place = s.place(m); i = r.map_info(m)
            file, title, song, _start = WORLDS.get(m, ('', place, i['song'] or -1, None))                                   # 0: what plays goes on (C0/036D: a map without a song leaves before it asks for one)
            rows.append({'name': place, 'title': title, 'map': file or (slug('%s %d' % (place or 'unnamed', m), m, taken) if self.has_map(m) else ''), 'song': song, 'lead': self.lead('maps', m)})
        T['maps'] = self.table('maps', {'name': 'text', 'title': 'text', 'map': 'text'}, rows, 'the map headers; name: the place as the game writes it; map: its file in maps/, empty for the trench (2) and maps without a first plane; 0 and 1 are the worlds (titles ours; song: on foot, EE/838B); song -1: the header has 0, and what plays goes on')
        place = lambda e: -1 if e is None else e - SCRIPTS; P, G, X, C = [], [], [], []; talk = module_people.Talk(); self.marked = set()
        for m in range(s.maps):
            P += self.dwellers(m, talk, place)
            for t in s.triggers(m): G.append({'map': m, 'x': t['x'], 'y': t['y'], 'event': place(t['event'])})
            shut = [v >> 4 & 1 for v in r.world_rules(m)] if m in WORLDS else None; land = r.world(m)[1] if shut else None       # a way on a square of a world that is closed on foot: a patch of the story opens it
            for e in s.exits(m): X.append(self.way(m, {**e, 'script': -1}, int(not (shut and shut[land[256 * e['y'] + e['x']]]))))
            for t in s.triggers(m):
                for there, e in self.leads(t['event'], m): X.append(self.way(m, {**e, 'x': t['x'], 'y': t['y'], 'wide': 1, 'high': 1, 'shows_name': 0, 'flags': 0, 'script': place(t['event'])}, there))
            for c in s.chests(m):
                kind_ = c['kind']; C.append({'map': m, 'x': c['x'], 'y': c['y'], 'mark': c['flag'], 'number': c['value'] if kind_ == 'item' else -1, 'gil': c['value'] if kind_ == 'gil' else 0, 'opened': 0, 'there': int(kind_ != 'battle'),
                                             'holds': ('empty', 'item', 'gil', 'battle').index(kind_), 'value': c['value']})
        about = '; event: its place in the script area (the offset from the start of the scripts), -1 where it has none'
        T['people'] = self.table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P), 'event': 'i32'}, P, 'the people of each map (tools/ff6_script.py) in the columns every module shares (docs/games/ff6-module.md says how each is filled); the rest are '
                                 'the game\'s own: at_x and at_y its square, looks 0 up, 1 right, 2 down, 3 left, wanders 3 who walks about' + about)
        T['talk'] = self.table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what people say in a new game, page by page: their scripts, followed with the flags a new game begins with up to the first thing that is not speech')
        T['figures'] = self.table('figures', module_pictures.table(())[0], self.figures,
                                  'field sprites, each a sheet as Dimensions lays its own out (tools/module_pictures.py): the poses of the table at C0/CD6C, each dot doubled. First the fourteen of the party; the others by the number of the sprite and, where it is not the usual one, of the palette; NAME-loop-N and NAME-thing-N: things and people who show the same few pictures over and over')
        T['triggers'] = self.table('triggers', {'map': 'ref:maps', 'event': 'i32'}, G, 'squares that begin an event when stepped on' + about)
        T['world_tiles'] = self.table('world_tiles', {'map': 'ref:maps'}, [{'map': w, 'tile': t, 'on_foot': 1 - (v >> 4 & 1), 'by_chocobo': 1 - (v & 1), 'landing': 1 - (v >> 1 & 1), 'hides_legs': v >> 5 & 1, 'battles': v >> 6 & 1, 'ground': v >> 8 & 7, 'veldt': v >> 13 & 1, 'rule': v}
                                                                               for w in WORLDS for t, v in enumerate(r.world_rules(w))], 'what the 256 tiles of each world do (EE/9B0B, the same words in Advance): 1 where one who travels so may go; ground: of the battle background, 0 to 7')
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32', 'to_number': 'i32', 'script': 'i32'}, X, 'the exits of each map: square, size, the map and square of arrival (to_number: as the game writes it; to_map: its row, -1 for "the map before"); script: -1, or the place of the event of this square that leads there, there 1 when it does so with the flags of a new game; ' + module_ways.SAYS + '; facing_to: facing (0 up, 1 right, 2 down, 3 left) as every module counts it')
        T['chests'] = self.table('chests', module_people.kinds(module_people.CHEST_COLUMNS, C), C, 'the chests of each map in the columns every module shares; mark: the number of the chest, by which the game remembers it (1E40); opened: the square with the tile the game puts there; holds: 0 nothing, '
                                 '1 an item (value: its number), 2 gil (value), 3 a battle (value: its number), which is not in the module yet, so that such a chest is not there')
        T['texts'] = self.table('texts', {'en': 'text'}, [{'en': r.dialogue(i), 'lead': i if i < 3084 else -1} for i in range(r.DIALOGUES)], 'the dialogues as the scripts number them; signs of the game stand as <hex>')
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': '', 'file': 'unnamed-%d.mid' % i, 'lead': i} for i in range(85)], 'the 85 songs under the cartridge\'s numbers; the game writes no titles')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': len(T['items']['rows']), 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [],
                                       "a new game's bag is not read for this game: no row is written, which does not say that the bag is empty")
        return T

    # ---- ways
    def way(self, m, e, there=1):
        """A row of the table `exits`: what the game writes and the columns every module shares. Out to one of the worlds (0, 1) nothing before it is remembered. On the way back the game puts one a square before the
        remembered one, looking the other way than one went in, whatever the exit says (C0/1A46, with 1FD2); here one stands on the remembered square and looks as one walked out."""
        to = e['map']; out = {'map': m, **{k: v for k, v in e.items() if k != 'map'}, 'to_number': to, 'to_map': to if to < self.s.maps else -1, 'way': 1 if to >= 0x1FE else 2 if to in WORLDS and m not in WORLDS else 0,
                              'remembers': e['sets_way_back'], 'facing_to': 4 if to >= 0x1FE else (0, 3, 1, 2)[e['facing']], 'there': there}
        return out

    def begun(self):
        """The flags the opening script sets before the first scene."""
        if not hasattr(self, '_begun'): self._begun = {(raw[0] - 0xD0) // 2 * 256 + raw[1] for _p, raw, _m in self.s.steps(OPENING) if 0xD0 <= raw[0] < 0xDE and not raw[0] & 1}
        return self._begun

    def leads(self, event, m):
        """[(1 or 0, exit)] of where the script of a square leads that does nothing but lead: another map, and no word, choice, battle or lot before or after it. First what a new game's flags choose (1), then
        what the other branches lead to (0). A longer script is a scene and leads nowhere here."""
        s, b = self.s, self.r.b; new = lambda n: self.present(n - 0x300) if 0x300 <= n < 0x700 else int(n in self.begun()); found = []; todo = [(event, 'foot' if m < 3 else 'field', (), None, 0, 1)]; tried = 0
        while todo and tried < 64:
            p, mode, back, to, many, first = todo.pop(); tried += 1; own = {}
            while many < 60:
                try: n = s.length(p, mode)
                except (ValueError, IndexError): break
                raw = b[p:p + n]; c = raw[0]; p += n; many += 1; field = mode == 'field'
                if c == (0xFE if field else 0xFF) or field and c == 0xFF:
                    if field and c == 0xFE and back: p, back = back[-1], back[:-1]; continue
                    if to: found.append((first, to))
                    break
                if field and c in (0x48, 0x4B, 0x4C, 0x4D, 0x4E, 0xB3, 0xB6, 0xB7, 0xBD, 0xBE): break
                if field and c == 0xB2: back += (p,); p = s.targets(raw)[0]
                elif 0xC0 <= c < 0xD0 if field else 0x80 <= c < 0xC0 and (mode == 'vehicle' or c >= 0xAC):
                    test = all if c >= (0xC8 if field else 0xB8) else any; words = [raw[i] | raw[i + 1] << 8 for i in range(1, len(raw) - 3, 2)]; goes = test(own.get(w & 0x7FFF, new(w & 0x7FFF)) == w >> 15 for w in words); there = s.targets(raw, mode)[0]
                    if not all(w & 0x7FFF in own or w & 0x7FFF in (0x127, 0x176) for w in words): todo.insert(0, (p if goes else there, mode, back, to, many, 0))
                    if goes: p = there
                elif field and 0xD0 <= c < 0xDE: own[(c - 0xD0) // 2 * 256 + raw[1]] = 1 - (c & 1)
                elif c in ((0x6A, 0x6B) if field else (0xD2, 0xD3)):
                    w = raw[1] | raw[2] << 8; to = {'map': w & 0x1FF, 'to_x': raw[3], 'to_y': raw[4], 'facing': w >> 12 & 3, 'sets_way_back': int(w >> 9 & 1 and (field or c == 0xD2))}; mode = s.world(raw, p)
        out = []
        for first, to in sorted(found, key=lambda q: -q[0]):
            if to not in [q for _f, q in out]: out.append((first, to))
        return out

    # ---- people
    def present(self, flag): return self.r.b[PRESENT + (flag >> 3)] >> (flag & 7) & 1

    def pages(self, i, speaker=''):
        """[(speaker, text)] of a dialogue. A face and `NAME: ` begin what somebody says; the answers of a choice are left out."""
        out = []; t = re.sub('<13[6a]><[0-9a-f]+>', '', self.r.dialogue(i))                       # these two are followed by how long they wait
        for page in t.split('<13>'):
            page = page.split('<15>')[0]
            for k, v in SIGNS.items(): page = page.replace(k, v)
            page = re.sub('<[0-9a-f]+>', '', page).replace('<', '').replace('>', ''); page = ' '.join(page.split())
            who = re.match(r"([A-Z][A-Za-z' .-]{1,22}): (?=\S)", page)
            if who: speaker = who.group(1); page = page[who.end():]
            if page: out.append((speaker, page))
        return out

    def said(self, event):
        """The pages somebody says in a new game: their script (tools/ff6_script.py) with the flags a new game begins with, up to a scene, a choice or its end."""
        if event is None: return []
        s, b = self.s, self.r.b; p = event; own = {}; out = []; back = []; s.choices = 2
        on = lambda n: own.get(n, self.present(n - 0x300) if 0x300 <= n < 0x700 else 0)
        for _ in range(600):
            c = b[p]; raw = b[p:p + s.length(p)]; p += len(raw)
            if c in (0x48, 0x4B): out += self.pages((raw[1] | raw[2] << 8) & 0x1FFF, out[-1][0] if out else ''); s.choices = s.count(raw) or s.choices
            elif c == 0xFE:
                if not back: break
                p = back.pop()
            elif c == 0xB2: back.append(p); p = s.targets(raw)[0]
            elif 0xC0 <= c < 0xD0:                                                # if any of up to eight flags is as asked, or all of them, it goes on elsewhere
                asked = [on(w & 0x7FFF) == w >> 15 for w in (raw[i] | raw[i + 1] << 8 for i in range(1, len(raw) - 3, 2))]
                if (any if c < 0xC8 else all)(asked): p = s.targets(raw)[0]
            elif 0xD0 <= c < 0xDE: own[(c - 0xD0) // 2 * 256 + raw[1]] = 1 - (c & 1)
            elif c in (0xFF, 0xB6, 0xB3, 0xBD, 0x6A, 0x6B, 0x4C, 0x4D, 0x8E, 0x96, 0x97, 0x99, 0x9B): break       # a choice, a jump by lot, another map, a battle, a fade, a shop
            elif c < 0x35 and any(0x80 <= x[0] < 0xB0 for _k, x in s.object_steps(raw)): break                    # somebody walks: a scene begins
        return out

    def dwellers(self, m, talk, place):
        """Rows of the table `people` for map m, the columns every module shares first."""
        everybody = self.s.npcs(m); out = []; ground = self.ground(m); speeds = 24, 12, 6, 3                       # steps of the game a square, C0/7ECA, beside the party's 6
        for n in everybody:
            raw = n['raw']; thing = bool(n['layer_bit'] and not n['ride']); x, y = n['x'], n['y']; loop = n['animation']; keeps = []
            if thing: figure, x, y = self.thing(n, everybody)
            else: figure = self.worn_by(n)
            solid = not (n['fixed_scroll'] or thing or raw[7] & 0x30); walks = n['moves'] == 3 and not thing
            if walks and ground: keeps = self.keeps(ground, x, y)
            out.append({'map': m, 'x': x, 'y': y, 'figure': figure, 'facing': 1 if loop or thing else (0, 3, 1, 2)[n['facing']], 'solid': int(solid), 'turns': int(not (raw[8] & 4 or loop or thing)),
                        'moves': int(bool(keeps)), 'treads': int(bool(loop or thing)), 'pause': 1, 'pace': speeds[n['speed']], 'keeps': keeps, 'over': int(bool(ground and solid and self.over(ground, x, y))),
                        'there': self.present(n['flag']), 'says': talk.of(self.said(n['event'])) if solid else [], 'event': place(n['event']), 'at_x': n['x'], 'at_y': n['y'], 'looks': n['facing'], 'wanders': n['moves'],
                        **{k: n[k] for k in ('palette', 'fixed_scroll', 'flag', 'layer_bit', 'speed', 'picture', 'layer', 'ride', 'animation')}})
        return out

    def ground(self, m):
        """(width, height, tiles of the first plane, properties of the tiles) of a map that has a file, or None."""
        if not self.has_map(m): return None
        i = self.r.map_info(m); w, h = i['sizes'][0]; return w, h, self.r.layer(i['tilemaps'][0]), self.r.properties(i['tile_properties'])

    @staticmethod
    def over(ground, x, y):
        """Whether somebody on (x, y) is spoken to over the square before them: closed, but no wall (F7), and one can stand behind it (C0/478E)."""
        w, h, tiles, p = ground; at = lambda i, j: p[tiles[j * w + i]] if 0 <= i < w and 0 <= j < h else 0xF7
        return any(at(x + dx, y + dy) & 7 == 7 and at(x + dx, y + dy) != 0xF7 and at(x + 2 * dx, y + 2 * dy) & 7 != 7 for dx, dy in module_people.STEPS)

    @staticmethod
    def keeps(ground, x, y):
        """The squares somebody who walks about can come to (C0/7BB1): those whose second byte has bit 7, and of the first byte 1 or 4 for who stands on the upper floor, 2 for the others."""
        w, h, tiles, p = ground
        if not (x < w and y < h): return []
        fit = (1, 4) if p[tiles[y * w + x]] & 7 in (1, 3) else (2,); seen = {(x, y)}; todo = [(x, y)]
        while todo:
            i, j = todo.pop()
            for q in ((i + dx, j + dy) for dx, dy in module_people.STEPS):
                if q in seen or not (0 <= q[0] < w and 0 <= q[1] < h): continue
                t = tiles[q[1] * w + q[0]]
                if p[256 + t] & 0x80 and p[t] & 7 in fit: seen.add(q); todo.append(q)
        return sorted(j * w + i for i, j in seen) if len(seen) > 1 else []

    # ---- their figures
    def colours(self, palette):
        import ff6_snes_media
        return list(ff6_snes_media.colours(self.r.cut(self.r.at(0x268000) + 32 * palette, 32)))

    def figure(self, name, make, walk=None, ticks=None):
        """The row of the table `figures` called `name`, begun when it is new."""
        if name not in self.worn:
            self.worn[name] = len(self.figures), make; self.figures.append({'name': name, 'walk': walk or module_pictures.WALK, 'ticks': ticks or module_pictures.TICKS})
        return self.worn[name][0]

    def worn_by(self, n):
        """The figure of a person: a row of `figures`, or None where the sprite has not the picture asked for."""
        i, palette = n['picture'], n['palette']; held = self.r.POSES_OF.get(self.r.sprite_span(i)[1] // 32, ()); usual = list(self.r.sprite_palette(i))[:16] == self.colours(palette)[:16]
        name = (self.names['party'][i] if i < PARTY else 'unnamed-%d' % i) + ('' if usual else '-%d' % palette); loop = n['animation']
        if not loop and set(range(9)) <= set(held): return i if usual and i < PARTY else self.figure(name, lambda: self.character(i, palette=palette))
        if not loop: poses = [((4, False), (7, True), (1, False), (7, False))[n['facing']]]
        else:
            first = LOOPS.get(loop, 0); poses = {0: [(first, False)], 1: [(first, False), (first, True)], 2: [(first + k, False) for k in range(2)], 3: [(first + k, False) for k in range(4)]}[n['facing']]
        if not {k for k, _t in poses} <= set(held): return None
        def make():
            pal = self.colours(palette) + [(0, 0, 0)] * 256; q = [module_pictures.doubled([bytes(row) for row in self.r.frame(i, k).rows], pal, turned) for k, turned in poses]; return self.turning(q)
        if all(module_pictures.empty(q) for q in (module_pictures.doubled([bytes(row) for row in self.r.frame(i, k).rows], [(0, 0, 0)] * 256) for k, _t in poses)): return None
        ride = n['ride'] if loop else 0; return self.figure('%s-loop-%s%d' % (name, ''.join('%x' % k + 't' * t for k, t in poses), ride), make, list(range(len(poses))), 2 << ride)

    @staticmethod
    def turning(pictures, times=1):
        cells = 'down', 'down step', 'down other step', 'fallen forward'; one = pictures[0]
        return module_pictures.sheet({'up': one, 'left': one, **dict(zip(cells, pictures))}, battle=False, times=times)

    def thing(self, n, everybody):
        """(figure, x, y) of a thing with pictures of its own (C0/547E, drawn at C0/64F5): one, two or four (C0/671D) of 16 x 16 dots or 32 x 32, on its square or beside that of another, moved by up to 14 dots."""
        raw = n['raw']; i = n['picture']; big = raw[8] >> 2 & 1; many = (1, 1, 2, 4)[n['facing']]; size = 32 if big else 16; down = raw[2] & 1; x, y = 16 * n['x'], 16 * n['y']
        if raw[2] & 2:                                                            # with somebody of this map: so many squares to the right of them, or below
            k = raw[1] & 0x1F
            if k >= len(everybody): return None, n['x'], n['y']
            x, y = 16 * everybody[k]['x'], 16 * everybody[k]['y']; by = (raw[1] & 0xE0) >> 1
        else: by = (raw[1] & 0xE0) >> 4
        x, y = (x, y + by) if down else (x + by, y); at = self.r.sprite_at(i); tiles = size // 8; turned = raw[0] >> 7; a = max(0, -(-(x + size - 32) // 16)) if size > 16 or x % 16 else x // 16; b = -(-(y + size - 16) // 16)
        def make():
            pal = self.colours(n['palette']) + [(0, 0, 0)] * 256; q = []; per = tiles * tiles; T = self.r.tiles(self.r.b[at:at + 32 * per * many], 4)
            for k in range(many):
                rows = [bytearray(48) for _ in range(48)]
                for t in range(per):
                    for r, line in enumerate(T[k * per + t] if k * per + t < len(T) else ()):
                        c = t % tiles * 8; r += t // tiles * 8
                        if turned: line = bytes(line)[::-1]; c = size - 8 - c
                        X, Y = x + c - (16 * a - 16), y + r - (16 * b - 32); rows[Y][X:X + 8] = bytes(line)
                q.append(module_pictures.doubled(rows, pal))
            return None if all(map(module_pictures.empty, q)) else self.turning(q, 2)
        dx, dy = x - 16 * a, y - 16 * b; ride = raw[8] >> 6 if False else n['ride']
        return self.figure('unnamed-%d-%d-thing-%d%s%d%s' % (i, n['palette'], many, 't' if turned else '', big, '' if dx == dy == 0 else '-%d-%d' % (dx + 16, dy + 32)), make, list(range(many)), 2 << ride), a, b

    # ---- maps
    def has_map(self, m):
        if m < 3: return False
        i = self.r.map_info(m)
        try: first = self.r.layer(i['tilemaps'][0])
        except Exception: return False
        return bool(first) and len(first) >= i['sizes'][0][0] * i['sizes'][0][1]

    def walls(self, m, w, h, first):
        """Lines of walls from the properties of the first plane's tiles: closed where the low three bits of the first byte are all set (C0/4E50); and the corners of slanted stairs, open to the stairs alone."""
        p = self.r.properties(self.r.map_info(m)['tile_properties']); bends = self.bends(w, h, first, p)
        return [''.join('#' if p[first[y * w + x]] & 7 == 7 and (x, y) not in bends else '%x' % bends[x, y] if (x, y) in bends else '.' for x in range(w)) for y in range(h)]

    @staticmethod
    def bends(w, h, first, p):
        """{closed square: the sides it opens}. On stairs the game steps slantwise: from a tile with bit 6 of the first byte (bit 7) to the right one comes to the square up (down) and to the right when that has the same bit, and
        back to the left (C0/48C5 to 4978) [HIGH]. The field of a module has no slanted step yet: one walks round the corner instead, over the lower of the two corner squares, which lets nobody in or out but on the stairs."""
        at = lambda x, y: p[first[y * w + x]]; out = {}; side = {(0, -1): 1, (0, 1): 2, (-1, 0): 4, (1, 0): 8}
        for y in range(h):
            for x in range(w - 1):
                a = at(x, y)
                for bit, dy in ((0x80, 1),) if a & 0x80 else ((0x40, -1),):
                    if a == 0xF7 or not a & bit or not 0 <= y + dy < h or at(x + 1, y + dy) == 0xF7 or not at(x + 1, y + dy) & bit: continue
                    low, high = ((x, y + 1), (x + 1, y)) if dy > 0 else ((x + 1, y), (x, y - 1)); corner = low if at(*low) & 7 != 7 or at(*high) & 7 == 7 else high
                    for q in ((x, y), (x + 1, y + dy)):
                        d = q[0] - corner[0], q[1] - corner[1]
                        if at(*corner) & 7 == 7: out[corner] = out.get(corner, 0) | side[d]
                        if at(*q) & 7 == 7: out[q] = out.get(q, 0) | side[-d[0], -d[1]]
        return out

    def fronts(self, m, w, h, first):
        """Lines of marks: whose upper part (bit 3 of the first byte) and lower part (bit 4) lies before the front halves of the planes: the program gives the figure's objects
        priority 3 there instead of 2 (C0/4FAC, 7C3C) [HIGH]. Its upper object is 16 x 16 dots, the lower 16 x 8: rows 0 to 31 and 32 to 47 of a doubled figure."""
        p = self.r.properties(self.r.map_info(m)['tile_properties']); return [''.join('.' if p[first[y * w + x]] & 7 == 7 else FRONT[p[first[y * w + x]] >> 3 & 3] for x in range(w)) for y in range(h)]

    def composed(self, m):
        """(width, height, layers, squares) of a map as the picture chip lays it (module_pictures.planes): the halves of the three planes in the console's order, mixed by the colour arithmetic at C0/FE00.
        The squares of its opened chests come last; self.opened says which: {(map, x, y): number}."""
        import ff6_snes_media
        r = self.r; i = r.map_info(m); chests = [(c['x'], c['y']) for c in self.s.chests(m) if c['kind'] != 'battle']; T4, T2, P3 = r.map_tiles(i); pal = ff6_snes_media.colours(r.cut(r.at(0x2DC480) + 256 * i['palette'], 256)); w, h = i['sizes'][0]
        maths, main, sub = r.cut(r.at(0xFE00) + 3 * i['maths'], 3); main |= 1; rates = r.cut(r.at(0xFE44) + 8 * i['scroll'], 4); tile = {}; halves = {}
        for l in range(3):
            n = i['tilemaps'][l]
            if not n or not (main | sub) >> l & 1: continue
            try: M = r.layer(n)
            except Exception: continue
            lw, lh = i['sizes'][l]; ox, oy = i['offsets'][l] if l == 0 or rates[2 * l - 2] == 16 else (0, 0); M = M + bytes(max(0, lw * lh - len(M)))
            tile[l] = [M[(y + oy) % lh * lw + (x + ox) % lw] for y in range(h) for x in range(w)]; ts = None if l == 2 else r.tileset(i['tilesets'][l]); T = T2 if l == 2 else T4
            for t in {*tile[l], *((CHEST_OPEN,) if l == 0 and chests else ())}:
                corners = []
                for q in range(4):
                    if l == 2: f = t >> 6; e = ((t & 63) * 4 + (q ^ f)) | (P3[t & 63] & 0x1C) << 8 | i['bg3_priority'] << 13 | f << 14
                    else: e = ts[t][q]
                    corners.append((T[(e & 0x3FF) % len(T)], r.shade3(e >> 10 & 7) if l == 2 else (e >> 10 & 7) * 16, e >> 14 & 1, e >> 15 & 1, e >> 13 & 1))
                halves[l, t] = module_pictures.halves(corners)
        layers, squares = module_pictures.planes(w, h, tile, halves, pal, maths, main, sub)
        chests = [q for q in chests if q[1] * w + q[0] < w * h and q[0] < w and tile[0][q[1] * w + q[0]] == CHEST]
        if chests:                                                                 # the same squares with the tile the game puts there, everything under the figures in one
            other, drawn = module_pictures.planes(len(chests), 1, {l: [CHEST_OPEN if l == 0 else t[y * w + x] for x, y in chests] for l, t in tile.items()}, halves, pal, maths, main, sub); known = {}
            for k, (x, y) in enumerate(chests):
                rows = [bytes(128)] * 16
                for one in other:
                    n = one['tiles'][0][k]
                    if one['under'] and n: rows = [module_pictures.over(a, b) for a, b in zip(rows, drawn[n - 1])]
                whole = b''.join(rows)
                if whole not in known: squares.append(rows); known[whole] = len(squares)
                self.opened[m, x, y] = known[whole]
        return w, h, layers, squares

    def world_built(self, w, name, tilesets):
        """The World of Balance or of Ruin as a new game shows it: the patches whose flag the opening sets are laid on (EE/9429). Where a tile hides the legs its lower half lies over the lower part of who stands there, and over nobody else [MEDIUM: how much, by sight]."""
        import ff6_snes_media
        r = self.r; n, M, F, T = r.world(w); M = bytearray(M); rules = r.world_rules(w); pal = [bytes((*c, 255)) * 2 for c in (list(r.world_palette(w)) + [(0, 0, 0)] * 256)[:256]]
        for flag, x, y, wide, high, tiles in r.world_changes(w):
            if flag in self.begun():
                for k, t in enumerate(tiles): M[(y + k // wide) % n * n + (x + k % wide) % n] = t
        used = sorted(set(M)); squares = []; at = {}
        for t in used: squares.append([b''.join(pal[c] for c in T[F[t][q]][y] + T[F[t][q + 1]][y]) for q in (0, 2) for y in range(8)]); at[t] = len(squares)
        legs = {t: 0 for t in used}
        for t in used:
            if rules[t] >> 5 & 1: squares.append([bytes(128)] * 8 + squares[at[t] - 1][8:]); legs[t] = len(squares)
        names = module_pictures.tilesets(tilesets, name, squares); rows = [M[n * y:n * y + n] for y in range(n)]; walls = [''.join('#' if rules[t] >> 4 & 1 else '.' for t in row) for row in rows]; sx, sy = WORLDS[w][3]
        y0, x0 = min((abs(x - sx) + abs(y - sy), y, x) for y in range(n) for x in range(n) if walls[y][x] == '.')[1:]
        return {'map': name, 'size': [n, n], 'dots': 32, 'sheets': names, 'layers': [{'under': True, 'tiles': [[at[t] for t in row] for row in rows]}, {'under': False, 'tiles': [[legs[t] for t in row] for row in rows]}],
                'walls': walls, 'front': [''.join('1' if legs[t] else '3' for t in row) for row in rows], 'start': {'x': x0, 'y': y0, 'facing': 'down'}}

    def world_picture(self, w): pal = (list(self.r.world_palette(w)) + [(0, 0, 0)] * 256)[:256]; return [b''.join(bytes(pal[c]) for c in row) for row in self.r.world_image(w)[2]]

    def map_built(self, m, name, tilesets):
        if m in WORLDS: return self.world_built(m, name, tilesets)
        w, h, layers, squares = self.composed(m); names = module_pictures.tilesets(tilesets, name, squares)
        first = self.r.layer(self.r.map_info(m)['tilemaps'][0]); walls = self.walls(m, w, h, first); front = self.fronts(m, w, h, first)
        if not any('.' in line for line in walls): walls = ['.' * w] * h
        y0, x0 = min((abs(x - w // 2) + abs(y - h // 2), y, x) for y in range(h) for x in range(w) if walls[y][x] == '.')[1:]
        return {'map': name, 'size': [w, h], 'dots': 32, 'sheets': names, 'layers': layers,
                'walls': walls, **({'front': front} if any(set(line) != {'.'} for line in front) else {}), 'start': {'x': x0, 'y': y0, 'facing': 'down'}}

    def character(self, sprite, battle=True, palette=None):
        """The sheet of field sprite `sprite` (module_pictures.py), each dot doubled; None for a thing that does not walk. The party's sprites are the same in battle; what Dimensions has no cell for comes below."""
        r = self.r; held = r.POSES_OF.get(r.sprite_span(sprite)[1] // 32, ())
        if not set(range(9)) <= set(held): return None
        pal = (list(r.sprite_palette(sprite)) if palette is None else self.colours(palette)) + [(0, 0, 0)] * 256; pose = lambda k: module_pictures.doubled([bytes(row) for row in r.frame(sprite, k).rows], pal); poses = {cell: pose(k) for cell, k in WALK.items()}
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
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None; self.opened = {}
        if 'maps' in only:
            made['maps'] = made['worlds'] = made['squares'] = made['squares closed'] = 0
            for m, row in enumerate(T['maps']['rows']):
                if not row['map']: continue
                one = self.map_built(m, row['map'], folder('tilesets')); module_check.map_written(row['map'], one, out)
                with open(os.path.join(folder('maps'), row['map'] + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), row['map'] + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                if m in WORLDS: made['worlds'] += 1; continue
                made['maps'] += 1; made['squares'] += one['size'][0] * one['size'][1]; made['squares closed'] += sum(line.count('#') for line in one['walls'])
            begin = T['maps']['rows'][START]['map'] or None
            for c in T['chests']['rows']: c['opened'] = self.opened.get((c['map'], c['x'], c['y']), 0)
            made['chests that are seen to open'] = sum(c['opened'] > 0 for c in T['chests']['rows'])
        else:
            for row in T['maps']['rows']: row['map'] = ''
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(self.names['party']):
                module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            nobody = {k for k, (row, make) in self.worn.items() if not (sheet := make()) or module_pictures.write(os.path.join(folder('figures'), k + '.png'), sheet)}
            made['figures of people and things'] = len(self.worn); assert not nobody, nobody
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
        here = [p for p in tables['people']['rows'] if p['there']]; people = len(here), sum(p['moves'] for p in here), sum(bool(p['says']) for p in here), sum(p['over'] for p in here)
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'magic', 'espers', 'formations', 'shops', 'maps', 'texts')}
        judged = module_pictures.judged(out, PARTY); every = module_pictures.judged(out); again = module_pictures.redrawn(out, lambda n: b.world_picture(n) if n in WORLDS else b.r.map_image(n)[2]); stand = Counter(); walls = {}
        for m, row in enumerate(tables['maps']['rows']):
            if row['map']:
                with open(os.path.join(out, 'maps', row['map'] + '.json'), encoding='utf-8') as f: walls[m] = json.load(f)['walls']
        for kind_, key in (('exits', 'exits'), ('chests', 'chests')):
            for x in tables[kind_]['rows']:
                w = walls.get(x['map'])
                if x['map'] in WORLDS: continue
                if w and x['y'] < len(w) and x['x'] < len(w[0]): stand[key] += 1; stand[key + ' on a free square'] += w[x['y']][x['x']] == '.'
        ways = tables['exits']['rows']; on = [walls[x['map']][x['y']][x['x']] == '.' for x in ways if x['map'] in WORLDS and x['there']]; out_ = {(x['to_map'], x['to_x'], x['to_y']) for x in ways if x['to_map'] in WORLDS}
        dry = sum(walls[w][y][x] == '.' for w, x, y in out_); led = sum(x['script'] >= 0 and x['there'] for x in ways), sum(x['script'] >= 0 and not x['there'] for x in ways)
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
            ('people and chests in the columns every module shares: who is there in a new game, who walks, who says something; every picture of theirs on a sheet; chests that are seen to open', people == (1250, 178, 479, 75) and T['talk'] == 844 and every.get('sheets') == every.get('laid out as Dimensions\'') == T['figures'] and made['chests that are seen to open'] == 240, (people, T['talk'], every, made['chests that are seen to open'])),
            ('rows of the tables', (T['monsters'], T['items'], T['magic'], T['espers'], T['formations'], T['shops'], T['maps'], T['characters'], T['figures'], T['texts'], T['songs']) == (423, 271, 256, 31, 645, 128, 431, 14, 307, 3262, 85) and T['people'] > 2200 and T['exits'] > 1300 and T['chests'] == 312, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 384, 'items': 256, 'magic': 256, 'espers': 27, 'formations': 576, 'shops': 128, 'maps': 415, 'texts': 3084}, lead),
            ('every monster has a file name of its own', len(set(names)) == 423 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names))),
            ('maps built with walls; both bytes of the properties tell the same tiles closed; exits lie on free squares and chests are closed ones', made['maps'] > 380 and 0.2 < share < 0.7 and clear > 0.9 * closed and stand['exits on a free square'] > 0.8 * stand['exits'] and stand['chests on a free square'] < 0.1 * stand['chests'], (made['maps'], round(share, 3), (clear, closed), dict(stand))),
            ('the two worlds: towns and caves lie on squares open on foot, and where the game lets one out into a world one can stand; ways that a script leads: in a new game, and later', made['worlds'] == 2 and len(on) == 85 and sum(on) == len(on) and dry == len(out_) > 5 and led[0] > 90, {'ways in on a free square': (sum(on), len(on)), 'places one is let out at': (dry, len(out_)), 'led by a script': led}),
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
