#!/usr/bin/env python3
"""Final Fantasy II as a game module of FFSeraph (format module/1, docs/modules/format.md), built locally from the owner's own Famicom cartridge.

  python3 -B tools/ff2_module.py --plan                                         # what the recipe takes from where
  python3 -B tools/ff2_module.py --root ROOT --check                            # build the tables and maps into a folder of their own, check them, throw them away
  python3 -B tools/ff2_module.py --root ROOT --out DIR/modules/ff2-famicom      # the module
  ... --only tables,maps                                                        # some kinds only: tables, monsters, figures, backdrops, maps, music

ROOT holds `Analysis/ff2/nes/` with the Japanese cartridge and, if the owner has them, the unreleased American version there (every name and text gets its English twin, `name_en`, `en`)
and *Dawn of Souls* in `Analysis/ff1/gba/` or `Analysis/ff2/gba/` (the names of the places and of the three who begin, for the Famicom shows and has none); or --nes, --english, --names.
The Japanese cartridge is the lead of this game's concordance (docs/games/ff2-concord.md), so a row's number is the game's own; the column `later` holds the number that the
WonderSwan Color uses (-1 or empty: none). The module is the owner's game: it is written outside every repository and never given on. Read-only; standard library only.
"""
import collections, functools, os, re, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff1_module import Famicom, find, judged, plain_line, run, seen, words
from ff3_module import twice
from ff4_module import slug
import module_people, module_pictures, module_ways

#: titles of the songs as the player of the PSP version lists them, by their number there, which is also that of Dawn of Souls (docs/games/ff2-psp.md)
TITLES = dict(enumerate(('Opening Theme', 'Battle Theme 1', 'Revival', 'Reunion', 'The Rebel Army', 'Town', 'Main Theme', 'Castle Pandaemonium', 'The Imperial Army', 'Chocobo Theme', 'Tower of the Magi', 'Escape!',
                         'Ancient Castle', 'Dungeon', "The Emperor's Rebirth", 'Victory', 'Waltz', "The Princess's Seduction", 'Game Over', 'Fanfare', 'Join the Party!', 'Goodnight', 'Battle Theme A', 'Battle Theme B', 'Battle Theme 2', 'Finale', 'Prelude'), 35))
PLAN = """The recipe of the module `ff2-famicom` (source: Final Fantasy II, Famicom, Japan; rows keep the game's numbers, the lead of data/ff2_concord.json)

  tables/monsters, acts, uses, rewards, items, magic, spells, formations, encounters, world_zones, shops, growth, start     the game's tables (data/ff2_nes.json), with the names
  tables/maps            the 256 maps and, last, the world: place, file in maps/, song, battles by chance
  tables/people, exits, chests, events      what stands on each map and what its squares do;  tables/persons: the 256 kinds of person, what each says, asks and does
  tables/scripts         the 26 scenes, step for step, as the game writes them (numbers only);  tables/words: the words one learns
  tables/texts           the texts of the eight lists, Japanese, and English from the unreleased American version when it is there;  tables/songs: the 31 songs
  tables/figures, characters      the nine who fight, on the map and in battle, as they begin or join
  tables/bag, starting_bag        the bag the format's provider items reads; a new game's is empty
  maps/, tilesets/       every map and the world on a sheet of its 128 squares, each dot doubled to squares of 32 (the field walks 32); walls by what a square does
  monsters/, figures/, backdrops/, music/     the game's pictures and its songs as MIDI

A new game begins on map 0, where the cartridge puts the party after its first battle.
Not in the module yet: scenes and people in the module's own form, ship, canoe, chocobo and airship, sounds, battles' shows."""



class Builder(Famicom):
    """Final Fantasy II."""
    EDITION = {'game': 'ff2', 'edition': 'nes-japan'}; TITLE = 'Final Fantasy II'; RULES = ('ff2-rounds', 'ff2-use', 'ff2-magic', 'ff2-equipment', 'ff2-battle', 'ff2-ai'); RESOURCES = ['items', 'mp']; PARTY = [0, 1, 2]
    MAPS, WORLD, START = 256, 256, 0; WAYS = {'down': 2, 'up': 3, 'left': 1}; BAG = 'the cartridge has 32 places of one thing each'; titles = TITLES; UNSEEN, CLOAKS, ROUND, EVERY = (0x19,), 3, False, (16,)
    #: cell of a character's sheet: pose of the battle, by the moments the program shows it in (docs/games/ff2-nes.md, "Members") [HIGH]; the further cells: the stroke with the left hand, the bow
    FIGHTS = {'waits': 1, 'strides': 2, 'strikes': 3, 'arm raised': 5, 'chants': 5, 'cheers': 5, 'kneels': 7, 'lies': 8}; MORE = (4, 6)
    LINES = {'lines': 0, 'more': 256, 'scenes': 512}

    def __init__(self, rom, english=None, names=None):
        import ff2_nes, ff2_nes_media, ff2_nes_people, ff2_nes_scenes, ff2_concord
        self.r = r = ff2_nes.Rom(rom); self.en = ff2_nes.Rom(english) if english else None; self.m = ff2_nes_media.Maps(r); self.world = ff2_nes_media.World(r); self.battle = ff2_nes_media.Battle(r); self.walk = ff2_nes_people.Walk(r); self.play = ff2_nes_scenes.Scenes(r)
        self.c = ff2_concord.Concord(); self.id = 'ff2-famicom'; self.names = {}; B = ff2_nes.BOOK; self.icons_en = {k: v for k, v in B['prototype']['pictures_in_text'].items() if k in ('9C', 'CC', 'CD', 'CE', 'CF', 'D0', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8')}
        self.lists = {k: v['count'] for k, v in B['texts'].items()}; self.of = self.battle.of_monster(); self.growth = B['values']['growth']; self.dawn = None
        if names: import ff2_gba; self.dawn = ff2_gba.Rom(names)

    def name(self, get): return {'name': words(get(self.r), {}), 'name_en': words(get(self.en), self.icons_en) if self.en else ''}
    def english(self, k, i): return re.sub(r'(<09>|<0A>| )+', ' ', self.en.said(k, i)).strip() if self.en else ''

    def begin(self, i):
        """The name of one of the three who begin, as the table `characters` has it."""
        p = self.r.party(i); v = self.c.to('characters', i, 'gba-usa') if self.dawn else []; return self.dawn.member_name(v[0]) if v else (self.en.party(i)['name'] if self.en else p['name'])

    def said(self, kind):
        """[(who speaks, a page)] of what a kind of person says when a new game's first question is theirs; keepers, services and things (from 192 on) have no line of their own."""
        import ff2_nes, ff2_nes_people as Q
        if kind >= 0xC0: return []
        b = self.r.b; mem = bytearray(0x10000); mem[0x6000:0x6020] = b[0x0AE0:0x0B00]; mem[Q.FLAGS:Q.FLAGS + 0x20] = b[0x0AC0:0x0AE0]; mem[Q.PEOPLE] = mem[Q.PEOPLE + 10] = kind; lists = ff2_nes.BOOK['people']
        for i in range(3): mem[0x6100 + 64 * i:0x6140 + 64 * i] = b[0x0F80 + 128 * i:0x0FC0 + 128 * i]; mem[0x6200 + 64 * i:0x6240 + 64 * i] = b[0x0FC0 + 128 * i:0x1000 + 128 * i]
        line = Q.Model(self.r).speak(kind, mem); rom = self.en or self.r
        if line is None: return []
        def sign(m):                                                        # 18 a name of the list, 10 a member, 09 a new line, 0A a new page; the rest is colour and place
            k = m[1].split(); return ' ' if k[0] == '09' else '\n' if k[0] == '0A' else words(rom.name(int(k[1], 16)), {}) if k[0] == '18' and len(k) > 1 else self.begin(int(k[1], 16)) if k[0] == '10' and len(k) > 1 and int(k[1], 16) < 3 else ''
        out = []
        for page in re.sub(r'<([^>]*)>', sign, rom.said(lists['lists'][kind >= lists['second_from']], line)).split('\n'):
            page = plain_line(page); who = re.match(r"([A-Z][\w' ]{0,15}) ?\u201c(.*)$", page); out.append((who[1].strip(), who[2].strip('\u201d ')) if who else ('', page))
        return out

    def monster(self, i):
        """(w, h, rows) of a monster, nothing where the ground of the battle shows (the first colour of a row, which no row uses again)."""
        p = self.battle.picture(*self.of[i]) if i in self.of else None
        return p and (p[0], p[1], [[None if c & 0x3F == 0x0F else c for c in row] for row in p[2]])

    def looks(self):
        first = {}
        for m in range(self.MAPS):
            for kind, *_ in self.m.people(m): first.setdefault(self.m.look(kind), (m, kind))
        return [(look, functools.partial(self.m.figure, m, kind)) for look, (m, kind) in sorted(first.items())]

    def character(self, who):
        poses = self.walks(lambda way, frame: self.m.walker(who, way, frame), self.WAYS); fight = lambda pose: twice(*seen(*self.battle.member(who, pose)))
        for cell, pose in self.FIGHTS.items(): poses[cell] = fight(pose)
        return module_pictures.sheet(poses, [fight(pose) for pose in self.MORE])

    def player(self, n):
        import ff2_nes_sound
        s = ff2_nes_sound.Sound(self.r); return ff2_nes_sound.Player(s, s.song(n))

    def entry(self, n):
        """Where one enters a map: from the world by its entrance (32 of them, 22 on squares of the world, the others for what the program does by itself), from other maps at the map's own
        place; a new game keeps 91, 116 for the world, beside Altair. A new game
        fights the battle 7F and goes in by entrance 0 (0F:C0A5): map 0, on the very square that starts scene 3."""
        return (self.r.b[0x0AE0 + 0x10], self.r.b[0x0AE0 + 0x11]) if n == self.MAPS else self.doors.get(n) or self.m.entry(n)

    @functools.cached_property
    def doors(self): used = self.world.entrances(); return {to[0]: to[1:] for to in map(self.world.entrance, [k for k in range(32) if k not in used] + list(used)) if to[1] or to[2]}

    def alike(self, n):
        """The maps with the layout of map ``n``: rooms of one drawing are maps of their own here, each entered at its own place, and what stands in the others cannot be reached."""
        return [k for k in range(self.MAPS) if self.r.layout_of(k) == self.r.layout_of(n)]

    def closed(self, n, v):
        """On foot a square is closed when bit 0 of its first byte is set (the way of moving is 1, 0F:C4FA); doors (bits 5 and 4: 20, 30) open when one walks into them, a chest (10) stops the party."""
        if n == self.MAPS: return bool(self.world.does(v)[0] & 1)
        return bool(self.does[v] & 1) and v not in (0x3A, 0x3B)

    @functools.cached_property
    def does(self): return [a for a, _b in self.m.lists(0)[3]]

    def grid(self, n):
        import ff2_nes_media
        if n == self.MAPS: rows, squares = self.world.rows(), [self.world.square(v) for v in range(128)]
        else:
            rows = self.m.squares(n); tiles, _b, colours, _d = self.m.lists(n); pat, pal = self.m.patterns(n), self.m.palette(n); squares = []; look = [[bytes(ff2_nes_media.COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]) for c in row] for row in pal]
            for s in range(128):
                row = look[colours[s] & 3]; out = [bytearray(48) for _ in range(16)]
                for k in range(4):
                    q = pat[16 * tiles[k][s]:16 * tiles[k][s] + 16]
                    for y in range(8): out[8 * (k >> 1) + y][24 * (k & 1):24 * (k & 1) + 24] = b''.join(row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1] for x in range(8))
                squares.append([bytes(x) for x in out])
        shut = [self.closed(n, v) for v in range(128)]; return [[v & 0x7F for v in row] for row in rows], squares, lambda v, _x, _y: shut[v], self.entry(n)

    def tables(self):
        r, T, table, row = self.r, {}, self.table, self.r.row; two = {'name': 'text', 'name_en': 'text', 'later': 'i32'}; W = self.MAPS
        rows = []
        for i in range(128): x = r.monster(i); x['acts'] = 255 if x['acts'] is None else x['acts']; rows.append({**self.name(lambda g: g.said('monsters', i)), **x, 'later': self.later('monsters', i)})
        files = self.named('monsters', [x['name_en'] for x in rows])
        for i, x in enumerate(rows): x['picture'] = files[i] + '.png'
        T['monsters'] = table('monsters', {**two, 'picture': 'text'}, rows, '0C:87C3 with its lists of sixteen values worked in (0C:9953), rank 05:9700, row of rewards 05:9780; acts 255: only strikes')
        T['acts'] = table('acts', {'acts': 'list:u8'}, [{'acts': list(row('acts', i).values())} for i in range(58)], '0C:8D73: eight things a monster may do, drawn with chances of 100; 0 a strike, n the row n - 1 of uses')
        T['uses'] = table('uses', {}, [row('uses', i) for i in range(135)], '0C:8336: what a thing, a book, a weapon or a monster does: a spell at a level')
        T['rewards'] = table('rewards', {'rewards': 'list:u8'}, [{'rewards': list(row('rewards', i).values())} for i in range(60)], '05:9800: eight rewards; from 240 on a sum of gil (list gil of start), else an item')
        gear = {t: {k: 0 for k in row(t, 0)} for t in ('weapons', 'armour')}; both = set(gear['weapons']) & set(gear['armour']); rows = []; name = lambda t, k: ('armour_' if t == 'armour' else 'weapon_') + k if k in both or k == 'kind' else k
        blank = {name(t, k): 0 for t in gear for k in gear[t]}
        for i in range(192):
            of = ('weapons', i - 0x30) if 0x30 <= i < 0x70 else ('armour', i - 0x6F) if 0x70 <= i < 0x98 else None; x = {**blank, **({name(of[0], k): v for k, v in row(*of).items()} if of else {})}
            rows.append({**(self.name(lambda g: g.name(i)) if i and i != 0x2F else {'name': '', 'name_en': ''}), 'kind': 0 if i in (0, 0x2F, 0x30) else 1 if i < 0x10 else 2 if i < 0x30 else 3 if i < 0x70 else 4 if i < 0x98 else 5, 'price': r.price(i), **x, 'teaches': i - 0x98 if i >= 0x98 else None, 'later': self.later('items', i)})
        T['items'] = table('items', {**two, 'teaches': 'ref:magic'}, rows, 'by the list of names (0A:8200): kind 1 of the story (1 to 15), 2 things (16 to 46), 3 shields and weapons (49 to 111, 0C:80F6), 4 armour (112 to 151, 0C:8000), 5 books of spells (152 to 191: teaches), 0 no thing (48 the bare hand); weapon_kind: 0 the hand, 1 shield, 2 knife, 3 staff, 4 spear, 5 sword, 6 axe, 7 bow; price 0E:8000 is what selling brings')
        T['magic'] = table('magic', two, [{**self.name(lambda g: g.name(192 + i)), **row('spells', i), 'later': self.later('magic', i)} for i in range(40)], 'the 40 spells one learns: names C0 to E7, rows 0C:85D9')
        T['spells'] = table('spells', two, [{**self.name(lambda g: g.said('attacks', i)), **row('spells', i), 'later': self.later('attacks', i - 40) if i >= 40 else -1} for i in range(70)], '0C:85D9: the 40 spells and thirty other things done in battle, names 05:B0BB')
        rows = []
        for i in range(256):
            f, who = row('formations', i & 127), r.formation(i & 127, i > 127); rows.append({'monsters': [m for m, _a, _b in who], 'least': [a for _m, a, _b in who], 'most': [b for _m, _a, b in who], 'no_flight': f['flags'] >> 3 & 1, 'ready_first': row('ready_first', i & 127)['chance'], 'later': self.later('formations', i)})
        T['formations'] = table('formations', {'monsters': 'list:ref:monsters', 'least': 'list:u8', 'most': 'list:u8', 'later': 'i32'}, rows, '0B:8620, 0B:8AA0, 0B:8BA0; from 128 on the second numbers of the battle 128 lower, its monsters in the other order; ready_first: chance of 100 that the monsters are (0B:8A20)')
        T['encounters'] = table('encounters', {'formations': 'list:ref:formations'}, [{'formations': list(row('groups', i).values())} for i in range(116)], '0B:8280: eight formations, drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64')
        T['world_zones'] = table('world_zones', {'encounters': 'ref:encounters'}, [{'encounters': row('world_zones', i)['group']} for i in range(128)], '0B:8200: the world in eight by eight fields of 32 squares, twice: the second half when bit 6 of 6012 is set')
        # maps
        marks = {n: self.m.marks(n) for n in range(W)}; does = self.m.lists(0)[3]; taken = set(); rows = []
        for n in range(W + 1):
            here = n == W; x, y = self.entry(n); p = '' if here else self.place(n); h = b'' if here else self.m.header(n)
            rows.append({'name': '', 'title': 'World Map' if here else p, 'place': p, 'map': 'world' if here else slug('%s %d' % (p or 'unnamed', n), n, taken), 'song': 4 if here else h[15] & 0x3F, 'x': x, 'y': y, 'layout': 0 if here else r.layout_of(n), 'encounters': 0 if here else row('map_group', n)['group'], 'rate': r.b[int(self.first_ten, 16)] if here else row('map_chance', n)['below'],
                         'gil_chests': 0 if here else h[0] >> 7, 'later': self.later('maps', n)})
        T['maps'] = table('maps', {'name': 'text', 'title': 'text', 'place': 'text', 'map': 'text', 'later': 'i32'}, rows, 'maps 0 to 255 and, as row 256, the world; map: its file; the game shows no names of places: place and title are that of Dawn of Souls, by the concordance; x, y: where one enters (00:B000, 00:B100), on the world where a new game has the party (6010); '
                               'song: byte 15 of the map\'s sixteen; a battle at a step when the number drawn is below rate (0B:8000; on the world on foot 62B6); encounters: its row (0B:8100; the world\'s in world_zones)')
        P, X, C, E = [], [], [], []; talk = module_people.Talk(); says = [talk.of(self.said(k)) for k in range(256)]
        for n in range(W):
            grid = self.m.squares(n); back = {v for v in range(0x39) if does[v][0] & 0xC0 == 0x40 or does[v][0] & 0xC0 == 0xC0}; shut = {v for v in range(128) if self.closed(n, v)}; way = self.m.header(n)[6]
            for k, x, y, flags, there in self.m.people(n): 
                walk = r.b[0xFE00 + k]; P.append({'map': n, 'person': k, 'x': x, 'y': y, 'moves': 1 - (flags >> 7), 'treads': flags >> 6 & 1, 'legs': flags >> 5 & 3, 'pace': 6 * ((walk & 15) + 1), 'pause': 6 * ((walk >> 4) + 1), 'there': int(there), 'look': self.m.look(k),
                                                  'over': module_people.behind(lambda i, j: 0 <= i < 32 and 0 <= j < 32 and grid[j][i] & 127 not in shut, x, y), 'figure': None, 'says': says[k], 'shop': k - 0xC0 if 0xC0 <= k < 0xDC else -1})
            for x, y, what, number in marks[n]:
                if number is None: continue
                if what == 'chest': kind, v = r.chest(number); C.append({'map': n, 'x': x, 'y': y, 'mark': number, 'number': -1 if kind == 'gil' else v, 'gil': v if kind == 'gil' else 0, 'battle': number & 31 if number >= 0xE0 else -1, 'later': self.later('chests', number)})
                elif number or what != 'door': tx, ty = self.m.entry(number); X.append({'map': n, 'x': x, 'y': y, 'kind': {'door': 0, 'way': 1, 'special': 2}[what], 'to_map': number, 'to_x': tx, 'to_y': ty})
            for x, y, what in self.m.leaves(n):                    # only those that can be stepped on from a square that is not one of them
                v = grid[y][x] & 127
                if v in shut or not any(0 <= i < 32 and 0 <= j < 32 and grid[j][i] & 127 not in back | shut for i, j in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))): continue
                tx, ty = self.m.world_way(way) if what == 'world' else (0, 0); X.append({'map': n, 'x': x, 'y': y, 'kind': 3 if what == 'world' else 4, 'to_map': W if what == 'world' else -1, 'to_x': tx, 'to_y': ty})
            for y, line in enumerate(grid):
                for x, v in enumerate(line):
                    a, b = does[v & 127]
                    if v & 127 < 0x39 and a & 8 and not a & 1 and b >= 3: E.append({'map': n, 'x': x, 'y': y, 'what': 'scene', 'number': b})
        for y, line in enumerate(self.world.rows()):
            for x, v in enumerate(line):
                a, b = self.world.does(v)
                if a & 0x80: to, tx, ty = self.world.entrance(b); X.append({'map': W, 'x': x, 'y': y, 'kind': 1, 'to_map': to, 'to_x': tx, 'to_y': ty})
                elif a & 0x40: E.append({'map': W, 'x': x, 'y': y, 'what': 'special', 'number': b})
        for x in X: x.update(way=(0, 0, 0, 2, 1)[x['kind']])
        T['talk'] = table('talk', module_people.TALK_COLUMNS, talk.rows(), 'what each kind of person says in a new game (0E:97A0, tools/ff2_nes_people.py), in English where the unreleased American version is there')
        T['people'] = table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, P), 'person': 'ref:persons', 'shop': 'i32'}, P, '00:B500, 00:BE00, in the columns every module shares (format.md, "People and chests"): kind of person, square, legs (1 never moves them, 2 moves them where it stands); there: in a new game; look: figures/unnamed-LOOK.png (25 shows nothing); shop: the one it keeps; how they walk: 03:AF91 to 03:B15B, 03:BE00')
        T['exits'] = table('exits', {'map': 'ref:maps', 'to_map': 'i32'}, X, 'kind 0 a door, 1 a way, 2 a door whose lock is open, 3 out to the world, 4 back to where one came from (to_map -1); of 3 and 4 only the squares one reaches first; ' + module_ways.SAYS)
        T['chests'] = table('chests', {**module_people.kinds(module_people.CHEST_COLUMNS, C), 'battle': 'i32', 'later': 'i32'}, C, '00:8C00, in the columns every module shares; mark: the number of the chest, by which the game remembers it; gil: numbers 208 to 223, 0E:8000; battle: the formation that guards it (numbers from 224 on), -1 none')
        T['events'] = table('events', {'map': 'ref:maps', 'what': 'text'}, E, 'scene: the square starts a scene, 7 and more of that number, 3 to 6 under a condition (0F:CF0F); special: squares of the world, 0F:C995')
        # who and what is told
        def lines(k):
            try: return self.walk.kind(k)
            except Exception: return []
        look = [self.m.look(k) for k in range(256)]; flags = self.r.b[0x0AC0:0x0AE0]
        T['persons'] = table('persons', {'bytes': 'list:u8', 'does': 'text', 'later': 'text'}, [{'look': look[k], 'there': flags[k >> 3] >> (k & 7) & 1, 'bytes': list(r.person(k)[1]) if k < 0xC0 else [], 'does': '\n'.join(lines(k)) if k < 0xC0 else '', 'later': self.later('events', 1000 + k, True)} for k in range(256)],
                             'the 256 kinds of person: the bytes the program copies for a kind (0E:97CA) and in words what it asks, says and does (0E:9923); 192 to 219 keep a shop, 220 to 223 ferry, airship, inn and sanctuary, from 224 on things that stand on a map; later: the scripts of the later versions that do the same')
        T['scripts'] = table('scripts', {'steps': 'list:u8', 'numbers': 'list:i16', 'later': 'text'}, [{'steps': [s[0] for _a, s in self.play.steps(n)[0]], 'numbers': [s[1] if len(s) > 1 else -1 for _a, s in self.play.steps(n)[0]], 'later': self.later('events', n, True)} for n in range(26)],
                            '0D:8000: the 26 scenes as the game writes them, steps and the number behind each (-1 none), docs/games/ff2-nes.md')
        where = collections.defaultdict(set)
        for x in P: where[x['shop']].add(x['map'])
        rows = []
        for n in range(28):
            s = row('shops', n); goods = [(s['thing_%d' % k], r.price(s['price_%d' % k])) for k in range(4) if s['thing_%d' % k]]; rows.append({'goods': [a for a, _b in goods], 'prices': [b for _a, b in goods], 'maps': sorted(where[n]), 'later': self.later('shops', n)})
        T['shops'] = table('shops', {'goods': 'list:ref:items', 'prices': 'list:u16', 'maps': 'list:ref:maps', 'later': 'i32'}, rows, '0E:860D: four wares each and their prices; the keeper is the person 192 and the number')
        T['words'] = table('words', two, [{**self.name(lambda g: g.name(0xF1 + i)), 'later': self.later('words', i + 1)} for i in range(15)], 'names F1 to FF: the words one can learn and ask about')
        T['texts'] = table('texts', {'list': 'text', 'ja': 'text', 'en': 'text', 'later': 'i32'}, [{'list': k, 'number': i, 'ja': r.said(k, i), 'en': self.english(k, i), 'later': self.later('messages', self.LINES[k] + i) if k in self.LINES else -1} for k, many in self.lists.items() for i in range(many)],
                           'the lists of data/ff2_nes.json by number: lines and more (what people say), scenes, names, menus, monsters, attacks, battle; en: the unreleased American version; signs of the game stand as <hex>, a new line as /')
        T['songs'] = self.songs(range(1, 31), 'the songs of 0D:9E00 but for 0, silence')
        # who fights
        people = [r.party(i) for i in range(9)]; at = lambda i: 0x0F80 + 128 * i; b = r.b; names = {p['who']: (p['name'], self.en.party(i)['name'] if self.en else '') for i, p in enumerate(people)}
        later = lambda who: (self.dawn.member_name(v[0]) if self.dawn and (v := self.c.to('characters', who, 'gba-usa')) else ''); shown = lambda i, who: later(i) or names[who][1]
        fig = [''] * 9
        for i, p in enumerate(people): fig[p['who']] = shown(i, p['who'])
        fig = self.named('figures', fig); self.figured(T, fig, 'the nine who fight: on the map 02:9B00 (the party is drawn as the first who stands, 0F:E4B3), in battle 09:9E00; sheets as Dimensions lays its own out (tools/module_pictures.py), each dot doubled; two further poses: a stroke with the left hand, the bow')
        rows = []; numbers = [k for k, v in people[0].items() if isinstance(v, int) and k not in ('who', 'evasion', 'magic_defence')]
        for i, p in enumerate(people):
            m, s = b[at(i):at(i) + 64], b[at(i) + 64:at(i) + 128]
            rows.append({'name': shown(i, p['who']), 'name_ja': p['name'], 'figure': p['who'], 'guest': int(i > 2), **{k: int(p[k]) for k in numbers}, 'head': m[0x19], 'body': m[0x1A], 'arms': m[0x1B], 'right': m[0x1C], 'left': m[0x1D], 'carries': [v for v in m[0x1E:0x20] if v], 'magic': [v - 192 for v in m[0x30:0x40] if v],
                         'weapon_levels': list(s[0:16:2]), 'weapon_points': list(s[1:16:2]), 'magic_levels': list(s[0x10:0x30:2]), 'magic_points': list(s[0x11:0x30:2]), 'evasion_level': s[0x30], 'evasion_points': s[0x31], 'magic_defence_level': s[0x32], 'magic_defence_points': s[0x33], 'later': self.later('characters', i)})
        T['characters'] = table('characters', {'name': 'text', 'name_ja': 'text', 'figure': 'ref:figures', **{k: 'ref:items' for k in ('head', 'body', 'arms', 'right', 'left')}, 'carries': 'list:ref:items', 'magic': 'list:ref:magic', 'later': 'i32', **{k: 'list:u8' for k in ('weapon_levels', 'weapon_points', 'magic_levels', 'magic_points')}}, rows,
                                '00:8F80, 128 bytes each: the three who begin and the six who join; levels as the game counts them, from 0; name: Dawn of Souls or the unreleased American version, for the player names the first three and the last')
        g = int(self.growth['at'], 16); T['growth'] = table('growth', {}, [{'number': b[g + i]} for i in range(self.growth['count'])], '05:%04X: sixteen bytes of the rules of what grows by use, as the cartridge has them (data/ff2_nes.json, values, growth)' % (g - 0x14000 + 0x8000))
        first = b[0x0AE0:0x0B00]; T['start'] = table('start', {'gil_sums': 'list:u16'}, [{'gil': int.from_bytes(first[0x1C:0x1F], 'little'), 'x': first[0x10], 'y': first[0x11], 'gil_sums': [r.gil(i) for i in range(16)], 'memory': list(first)}], 'a new game: 00:8AE0 to 6000; the purse at 601C, the place on the world at 6010; gil_sums: what rewards from 240 on are (05:99E0)')
        T.update(self.bag(192, [], 'a new game carries nothing (6060 to 607F)')); return T

    @property
    def first_ten(self): return '%X' % (0x0F80 + 128 * 2 + 64 + 0x36)      # the third member's last ten bytes are the game's: 62B6 on


def check(rom, english=None, names=None):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom, english, names); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps')); _m, tables = module_check.load(out); T = {k: len(t['rows']) for k, t in tables.items()}; say = judged(b, out, tables, made)
        later = {k: sum(1 for row in tables[k]['rows'] if row['later'] not in (-1, '')) for k in ('monsters', 'items', 'magic', 'formations', 'maps', 'chests', 'shops', 'persons', 'scripts', 'songs', 'characters', 'words')}
    return say + [('rows of the tables', (T['monsters'], T['items'], T['magic'], T['spells'], T['formations'], T['maps'], T['persons'], T['scripts'], T['shops'], T['words'], T['songs'], T['figures'], T['characters'], T['starting_bag']) == (128, 192, 40, 70, 256, 257, 256, 26, 28, 15, 30, 55, 9, 0), T),
                  ('rows that name their number in the later versions, as the concordance has them', (later['monsters'], later['magic'], later['formations'], later['maps'], later['shops'], later['scripts'], later['words'], later['characters']) == (128, 40, 256, 255, 28, 22, 15, 9) and later['persons'] == 206, later)]


PLACES = {'nes': ('nes', ('Final Fantasy II (Japan).nes', '*(Japan)*.nes'), 'the Japanese Famicom cartridge of Final Fantasy II (.nes)'), 'english': ('nes', ('*(USA)*Proto*.nes', '*Proto*.nes'), 'the unreleased American version, for the English names and texts'),
          'names': ('gba', ('*.gba',), 'Dawn of Souls (.gba), for the names of the places and of the three who begin')}

if __name__ == '__main__': sys.exit(run(Builder, check, PLAN, __doc__, PLACES))
