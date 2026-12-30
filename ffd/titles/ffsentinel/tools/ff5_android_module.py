#!/usr/bin/env python3
"""Final Fantasy V for Android as a game module of FFSeraph (format module/1), built from the files of the owner's own game and from nothing else.

Used through tools/ff5_module.py:
  python3 -B tools/ff5_module.py --root ROOT --look android --check
  python3 -B tools/ff5_module.py --root ROOT --look android --out DIR/modules/ff5-android [--only tables,maps,...]

Why this version: its engine is the sibling of Final Fantasy Dimensions' (docs/games/ff5-module.md). Its maps are maps of a module already, its
pictures are PNG in a wrapper, its songs Ogg with loop points, its words twelve languages. The tables are Android's own records under Android's own
numbers (events, battles and shops of this version name them); every table carries `lead`, the row's number in the Japanese cartridge, where the
concordance knows it (docs/games/ff5-concord.md).

Walls (FieldClass2::IsPassMoveEnable, libff5lib.so.c 145288; LoadChipAttribute 149428): on foot a chip has four quarters, each with the directions open
(bytes 15, 17, 19, 21 of its record in capk2.dat) and a kind (bytes 16, 18, 20, 22) that picks a mask; the chip is the one on the layer the figure
walks. Kind 1 is closed (measured: 60 % of the walking layers' squares, 8 % of the people one talks to, who stand behind counters). A square of the
module is blocked when all four quarters are closed, or its floor plane says wall; a floor plane's "always passable" opens it.
Read-only on the inputs; standard library only.
"""
import json, os, re, struct, sys, tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff4_module import slug, kind
import ff5_android_people, module_people, module_pictures, module_ways

EDITION = {'game': 'ff5', 'edition': 'android'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'backdrops', 'tilesets', 'maps', 'music', 'sounds')
LANGUAGES = ('ja', 'en', 'fr', 'zh_hans', 'zh_hant', 'de', 'it', 'es', 'ko', 'ru', 'pt', 'th')
RULESET = {'name': 'ff5', 'party': {'active': 4, 'reserve': 1, 'parties': 1}, 'turns': 'ff5-atb', 'growth': ['ff5-levels'], 'abilities': ['ff5-jobs'],
           'resources': ['mp', 'items'], 'equipment': 'ff5-equipment', 'battle': 'ff5-battle', 'monsters': 'ff5-ai',
           'menus': ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
#: fields of the records whose meaning is proven by their equality with the cartridge's values (docs/games/ff5-concord.md); the others keep the place the program loads them to
KNOWN = {'monsters': {'rt_08': 'level', 'rt_0c': 'hp', 'rt_10': 'mp', 'rt_14': 'exp', 'rt_18': 'gil'}, 'magic': {'rt_1c': 'mp_cost'}}
#: table: (section of boot_data_ad.dat, section of system_message.dat with its names, kind of the concordance)
RECORDS = {'monsters': ('monsters', 12, 'monsters'), 'items': ('items', 6, 'items'), 'magic': ('magic', 8, 'magic'), 'jobs': ('jobs', 7, 'jobs'),
           'passive_abilities': ('passive_abilities', 9, None), 'command_abilities': ('command_abilities', 5, None), 'damage_programs': ('damage_programs', None, None),
           'mixing_a': ('mixing_a', None, None), 'mixing_b': ('mixing_b', None, None)}
#: cell of a character's sheet: cell of the game's own. FIELD in the walking part; FIGHTS counted from the fifth row of a member's sheet (record 0 of btlanm_sp.dat), FIGHTS_JOB in the sheet of a job (record 1)
FIELD = {'down': 0, 'down step': 1, 'down other step': 2, 'up': 3, 'up step': 4, 'up other step': 5, 'left': 6, 'left step': 7, 'left other step': 8, 'fallen forward': 9, 'eyes shut': 10, 'waves': 23, 'waves wide': 24}
FIGHTS = {'waits': 0, 'guards': 1, 'kneels': 2, 'is hit': 3, 'walks on': 4, 'strides': 5, 'strikes': 6, 'arm raised': 7, 'cheers': 8, 'lies': 9, 'chants': 10, 'chants on': 11}
FIGHTS_JOB = {**{k: v for k, v in FIGHTS.items() if v < 9}, 'chants': 9, 'chants on': 10}
FIGURE, FEET = 56, 52                                                   # a cell of a walking figure; row 0 of a sheet: three pictures down, three up, three to the left


def folder_of(path):
    """The folder with the game's files: `path` itself when it is one, else the .obb unpacked (tools/onepack.py) into a folder of its own that is
    thrown away when the program ends. The archive is only read."""
    if os.path.isdir(path): return path
    import atexit, shutil, tempfile, onepack
    _head, entries, b = onepack.read(path); tmp = tempfile.mkdtemp(prefix='ff5-android-'); atexit.register(shutil.rmtree, tmp, True)
    for e in entries:
        with open(os.path.join(tmp, os.path.basename(e['name'])), 'wb') as f: f.write(b[e['start']:e['start'] + e['size']])
    return tmp


class Android:
    def __init__(self, folder):
        import ff5_concord, boot_schema, msd
        self.d = folder; self.c = ff5_concord.Concord(); self.id = 'ff5-android'; self.names = {}
        with open(self.path('boot_data_ad.dat'), 'rb') as f: self.boot = f.read()
        with open(os.path.join(HERE, '..', 'schemas', 'ff5_android_boot_data_ad.json'), encoding='utf-8') as f: self.schema = json.load(f)
        self.walk = lambda name: next(x for x in boot_schema.walk(self.boot, self.schema, want=name)[1] if x['name'] == name)['rows']
        with open(self.path('system_message.dat'), 'rb') as f: sm = f.read()
        n = struct.unpack_from('<I', sm, 0)[0]; at = struct.unpack_from('<%dI' % (n + 1), sm, 4)
        self.words = lambda section, per=1: msd.read_table(sm, at[section], per)[0]
        self.source = lambda where: {**EDITION, 'from': where}

    def path(self, name): return os.path.join(self.d, name)
    def lead(self, what, n): v = self.c.back(what, n, 'android'); return -1 if v is None else v

    def table(self, name, columns, rows, where):
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k in kinds: continue
            v = [row[k] for row in rows]; kinds[k] = 'list:' + kind([x for one in v for x in one]) if isinstance(v[0], list) else kind(v)
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    def records(self, name):
        """A table of boot_data_ad.dat as rows: `name` in English where the game's texts have one, `name_ja` as the record bears it, then its fields."""
        section, words, concord = RECORDS[name]; per = 2 if words in (5, 6, 7, 8, 9) else 1; texts = self.words(words, per) if words is not None else []; rows = []
        for i, r in enumerate(self.walk(section)):
            row = {}
            if words is not None: row['name'] = texts[i][1][0] if i < len(texts) else ''
            if 'name' in r: row['name_ja'] = r['name']
            for k, v in r.items():
                if k in ('index', 'at', 'name'): continue
                key = KNOWN.get(name, {}).get(k) or ('unknown_' + k[3:] if k.startswith('rt_') else k)
                if isinstance(v, list) and v and isinstance(v[0], list):
                    for q in range(len(v[0])): row['%s_%d' % (key, q)] = [x[q] for x in v]
                else: row[key] = v
            if name == 'monsters': row['model'] = r['rt_84'][4]; row['model_variant'] = r['rt_98']      # BattleClass::SetBtlEnemyParam 100911: +0x94 and +0x98 go to SetBtlEnemyModel
            if concord: row['lead'] = self.lead(concord, i)
            rows.append(row)
        return rows

    def stands(self, row_of):
        """What stands on the maps, read from their events: (people, exits, chests, battles) as rows. An exit, a chest and a fight are an event that sets
        variables of bank 2 and calls the common event 260, 259 or 257. Event 260 hands them to MAP_CHANGE: map, layer, x, y, direction; 5 is the sound,
        7 whether the picture goes dark [HIGH: read in the event]."""
        import ff5_maps
        table = ff5_maps.opcode_table(); people, exits, chests, battles = [], [], [], []; groups = (self.c.pair('events', 'android') or {}).get('groups', {})
        for n, info, layers, floors, events in self.maps():
            if n % 100000 >= 9999 or n not in row_of: continue
            here, boxes = self.dwellers.rows_of(row_of[n], info, layers, floors, events); people += [{**p, 'lead_event': groups.get(str(n * 1000 + p['event']), [-1])[0]} for p in here]; chests += boxes
            bank = n // 100000 * 100000
            for e in events:
                r = e['record']; x, y, w, h = r[2], r[3], max(1, r[4]), max(1, r[5]); there = self.there(r); last = None
                for raw in e['commands']:
                    name, a = ff5_maps.decode_command(raw, table)
                    if name == 'VARIABLE_SET_LIST' and a['bank'] == 2: last = dict(map(tuple, a['pairs']))
                    elif name == 'CALL' and last is not None:
                        here = {'map': row_of[n], 'event': e['id'], 'x': x, 'y': y}; v = lambda k: last.get(k, 0)
                        if a['event'] == 260: exits.append({**here, 'wide': w, 'high': h, 'layer': r[0x30], 'start': r[10], 'to_number': bank + v(0), 'to_map': row_of.get(bank + v(0), -1), 'to_layer': v(1), 'to_x': v(2), 'to_y': v(3), 'way': 0, 'facing_to': v(4), 'sound': v(5), 'unknown_6': v(6), 'fades': v(7), 'unknown_8': v(8), 'there': int(there and r[10] in (1, 6, 7, 8)), 'asked': int(r[10] in (1, 8))})
                        elif a['event'] == 257: battles.append({**here, 'formation': v(0), 'unknown_1': v(1), 'unknown_4': v(4), 'unknown_5': v(5), 'unknown_6': v(6), 'unknown_7': v(7)})
        return people, exits, chests, battles

    @staticmethod
    def there(r):
        """Whether an event stands on its map in a new game: its conditions (CheckEventAppear) with every flag and variable 0, nothing in the bag, the first member alone, no time running."""
        flags = all(not r[at] or not r[at + 4] for at in (0x0B, 0x10)); value, how = struct.unpack_from('>iB', r, 0x19)
        holds = not r[0x15] or {0: value == 0, 1: value != 0, 2: 0 > value, 3: 0 < value, 4: 0 >= value, 5: 0 <= value, 8: value != 0}.get(how, False)
        return flags and holds and not r[0x1E] and (not r[0x21] or struct.unpack_from('>H', r, 0x22)[0] == 0) and not r[0x24]

    def songs(self):
        """[(id, loop start, loop end, repeats)] of the music files snd0_ID.dat."""
        with open(self.path('bgm_loop.dat'), 'rb') as f: b = f.read()
        flags = b[2:2 + struct.unpack_from('>H', b, 0)[0]]; out = []
        for i in range(1, 256):
            p = self.path('snd0_%d.dat' % i)
            if not os.path.isfile(p): continue
            with open(p, 'rb') as f: head = f.read(16)
            first, last = struct.unpack_from('<2I', head, 8) if head[:4] == b'mtxs' else (-1, -1)
            out.append((i, first, last, int(i < len(flags) and bool(flags[i]))))
        return out

    def chips(self):
        """{sheet: [record of 23 bytes of each chip]} of capk2.dat."""
        if not hasattr(self, '_chips'):
            with open(self.path('capk2.dat'), 'rb') as f: b = f.read()
            n = struct.unpack_from('<I', b, 0)[0]; at = struct.unpack_from('<%dI' % (n + 1), b, 4); self._chips = {}
            for s in range(n): k = struct.unpack_from('>h', b, at[s] + 3)[0]; self._chips[s] = [b[at[s] + 5 + 23 * i:at[s] + 28 + 23 * i] for i in range(k)]
        return self._chips

    def maps(self):
        """Every map of the three banks: (number, info, layers of (chip, slot) words, floor planes by layer, events)."""
        import ff5_maps
        for bank in ff5_maps.banks(self.d):
            _index, packs = ff5_maps.all_chunks(self.d, bank)
            for p in packs:
                for e in p['entries']:
                    b = p['data'][e['offset']:e['offset'] + e['size']]; c = ff5_maps.read_chunk(b); i = c['info']; w, h = i['width'], i['height']
                    layers = {k: struct.unpack_from('>%dH' % (w * h), b, l['tile_at']) for k, l in enumerate(i['layers']) if l['tile_at'] is not None}
                    floors = {k: b[l['floor_at']:l['floor_at'] + w * h] for k, l in enumerate(i['layers']) if l['floor_at'] is not None}
                    yield bank * 100000 + e['map'], i, layers, floors, c['events']

    def walls(self, info, layers, floors):
        """(lines of walls, squares closed, squares half closed, the layer walked) from the chips of the layer the figure walks and its floor plane."""
        w, h = info['width'], info['height']; walk = info['spawn']['layer'] if info['spawn']['layer'] in layers else min(layers); L = layers[walk]; F = floors.get(walk)
        sheets = [s['mc'] for s in info['chip_slots']]; chips = self.chips(); rows = []; closed = half = 0
        for y in range(h):
            line = ''
            for x in range(w):
                v = L[y * w + x]; rec = chips.get(sheets[v & 255] if v & 255 < 2 else -1, []); r = rec[v >> 8] if v >> 8 < len(rec) else None
                shut = [r[16 + 2 * q] == 1 or r[15 + 2 * q] == 0 for q in range(4)] if r else [False] * 4
                wall = all(shut); f = F[y * w + x] if F else 0
                if f == 1: wall = True
                elif f == 2: wall = False
                half += any(shut) and not wall; closed += wall; line += '#' if wall else '.'
            rows.append(line)
        return rows, closed, half, walk

    def tables(self):
        T = {}
        for name in RECORDS:
            rows = self.records(name); text = {k: 'text' for k in ('name', 'name_ja') if rows and k in rows[0]}
            T[name] = self.table(name, text, rows, '%s of boot_data_ad.dat (schemas/ff5_android_boot_data_ad.json); names: system_message.dat' % RECORDS[name][0])
        rows = [{'length': r['length'], 'a': [p[0] for p in r['pairs']], 'b': [p[1] for p in r['pairs']]} for r in self.walk('encounter_groups')]
        mon = T['monsters']['rows']; taken = set(); self.models = {}
        for i, row in enumerate(mon):                                             # a picture bears the name of the first monster that wears it
            if i and row['model'] < 0x200 and row['model'] not in self.models and os.path.isfile(self.path('mon%d_%d.dat' % (row['model'], row['model_variant']))): self.models[row['model']] = slug(row['name'], row['model'], taken)
        for row in mon:
            row['picture'] = self.models[row['model']] + '.png' if row['model'] in self.models and row['model_variant'] == 0 else ''
            row['figure_picture'] = 'unnamed-%d-%d.png' % (row['model'] - 0x200, row['model_variant']) if row['model'] >= 0x200 and os.path.isfile(self.path('fldchr%d_%d.dat' % (row['model'] - 0x200, row['model_variant']))) else ''
        T['monsters']['columns'].update({'picture': 'text', 'figure_picture': 'text', 'model': 'u16', 'model_variant': 'u8'})
        T['encounter_groups'] = self.table('encounter_groups', {'a': 'list:i32', 'b': 'list:i32'}, rows, 'encounter_groups of boot_data_ad.dat: up to four pairs')
        import ff5_form
        bank = ff5_form.read(self.path('form.bin'))['data'][0]; rows = []
        for i, at in enumerate(bank['table']):
            if not at: break
            r = bank['by_offset'][at]; rows.append({'flags': r['flags'], 'script': r['v_b680'], 'abp': r['v_a82c'], 'escape': r['v_a830'], 'layout': r['layout'], 'monsters': [m['monster'] for m in r['monsters']],
                                                    'x': [m['x'] for m in r['monsters']], 'y': [m['y'] for m in r['monsters']], 'monster_flags': [m['flags'] for m in r['monsters']], 'lead': self.lead('formations', i)})
        T['formations'] = self.table('formations', {'monsters': 'list:ref:monsters', 'x': 'list:i16', 'y': 'list:i16', 'monster_flags': 'list:u8', 'script': 'i16', 'abp': 'i16', 'escape': 'i16', 'layout': 'i16'}, rows, 'form.bin (docs/games/ff5-android-battle.md)')
        people = [slug(r[1][0], i, set()) for i, r in enumerate(self.words(4)[:5])]; self.people = people
        figures = module_pictures.table(people)[1]; self.dwellers = ff5_android_people.Dwellers(self, figures)
        T['characters'] = self.table('characters', {'name': 'text', 'face': 'text', 'figure': 'ref:figures'}, [{'name': r[1][0], 'face': people[i] + '.png', 'figure': i} for i, r in enumerate(self.words(4)[:5])],
                                     'the first five names of system_message.dat, part 4; faces face0_0 to face4_0')
        places = [r[1][0] for r in self.words(10)]; offsets = (self.c.pair('maps', 'android') or {}).get('offsets', {}); taken = set(); rows = []
        for n, info, layers, _floors, events in self.maps():
            place = places[info['place_name']] if 0 <= info['place_name'] < len(places) else ''; off = offsets.get(str(n), [0, 0])
            built = bool(layers) and 0 < info['width'] <= 1024 and 0 < info['height'] <= 1024 and n % 100000 < 9999
            rows.append({'number': n, 'name': place, 'title': place, 'map': slug('%s %d' % (place or 'unnamed', n), n, taken) if built else '', 'width': info['width'], 'height': info['height'], 'song': info['music'], 'events': len(events),
                         'lead': self.lead('maps', n), 'dx': off[0], 'dy': off[1]})
        T['maps'] = self.table('maps', {'name': 'text', 'title': 'text', 'map': 'text', 'dx': 'i16', 'dy': 'i16'}, rows, 'the map packs mpk*.dat; number: bank * 100000 + id; name: part 10 of system_message.dat; lead with dx, dy: the cartridge\'s map and the offset of its squares')
        import msd
        with open(self.path('msg0.dat'), 'rb') as f: recs = msd.read_table(f.read(), 0, 2)[0]
        back = {}
        for lead, v in enumerate((self.c.pair('messages', 'android') or {}).get('to', [])):
            if v is not None: back.setdefault(v, lead)
        T['texts'] = self.table('texts', {k: 'text' for k in LANGUAGES}, [{**{k: r[q][0] for q, k in enumerate(LANGUAGES)}, 'lead': back.get(i, -1)} for i, r in enumerate(recs)], 'msg0.dat: twelve languages a record; lead: the cartridge\'s dialogue that begins with it')
        titles = [r[1][0].strip() for r in self.words(15)]; title = {r['rt_04']: titles[r['rt_00']] for r in self.walk('sound_player') if 0 <= r['rt_00'] < len(titles)}; taken = set()
        self.song_files = {i: slug(title.get(i, ''), i, taken) for i, _a, _z, _r in self.songs()}
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text', 'loop_first': 'i32', 'loop_last': 'i32'},
                                [{'name': title.get(i, ''), 'file': self.song_files[i] + '.ogg', 'number': i, 'loop_first': a, 'loop_last': z, 'repeats': rep, 'lead': self.lead('songs', i)} for i, a, z, rep in self.songs()],
                                'snd0_ID.dat: an Ogg file behind a head with the loop\'s first and last sample; repeats: bgm_loop.dat; name: the title the game\'s music player shows for it (sound_player of boot_data_ad.dat: title, file)')
        row_of = {row['number']: i for i, row in enumerate(T['maps']['rows'])}; people, exits, chests, battles = self.stands(row_of)
        T['people'] = self.table('people', {**module_people.kinds(module_people.PEOPLE_COLUMNS, people), 'lead_event': 'i32'}, people, 'the events of the maps that have a figure or answer, in the columns every module shares (docs/games/ff5-module.md says how each is filled); then the game\'s own: event, layer, '
                                 'sheet_number and variant (fldchrS_V.dat), record, group and animation (field_anm.dat), start (1 = when spoken to), blocks, movement; lead_event: the cartridge\'s event it plays, where the concordance knows it')
        T['talk'] = self.table('talk', module_people.TALK_COLUMNS, self.dwellers.talk.rows(), 'what people and places say in a new game, page by page: msg0.dat in English, by the commands of their event with every flag 0, up to the first thing that is not speech')
        T['figures'] = self.table('figures', module_pictures.table(())[0], figures, 'laid as Dimensions lays its own sheets out (tools/module_pictures.py): fldchr10_0 to fldchr14_0, the five without a job; then the sheets of people (unnamed-SHEET-VARIANT) and of things: '
                                  'unnamed-SHEET-VARIANT-RECORD-ANIMATION, the pictures of an animation of field_anm.dat')
        T['exits'] = self.table('exits', {'map': 'ref:maps', 'to_map': 'i32', 'to_number': 'u32'}, exits, 'events that set the variables of bank 2 and call the common event 260: the map they lead to (to_map: its row, -1 where none is there) and the square of arrival; start: how the event starts (1 asked for, 6 stepped on, 7 stood on); there: it stands on its map in a new game and starts by one of these; layer: the one it lies on; ' + module_ways.SAYS)
        T['chests'] = self.table('chests', {**module_people.kinds(module_people.CHEST_COLUMNS, chests), 'battle': 'i32'}, chests, 'events that call the common event 259, in the columns every module shares; mark: their flag of bank 3; closed and opened: '
                                 'the picture of its event, and the one it leaves behind (0: none); battle: the formation that jumps out of it, or -1')
        T['map_battles'] = self.table('map_battles', {'map': 'ref:maps', 'formation': 'ref:formations'}, [b for b in battles if 0 <= b['formation'] < len(T['formations']['rows'])], 'events that call the common event 257: the battle they start')
        import ff5_places
        sold = {}
        for key, o in sorted(ff5_places.There(self.d).maps.items()):
            for e in o['events']:
                for what, wares in e['shops']: sold.setdefault((what, wares), ff5_places.number(key) * 1000 + e['id'])
        back = {v: i for i, v in enumerate((self.c.pair('shops', 'android') or {}).get('to', [])) if v is not None}
        T['shops'] = self.table('shops', {'goods': 'list:u16', 'event': 'u32'}, [{'kind': what, 'goods': list(wares), 'event': ev, 'lead': back.get(ev, -1)} for (what, wares), ev in sorted(sold.items(), key=lambda x: x[1])],
                                'the different sets of wares that events sell (kind 0 items, 1 magic); event: the first event that sells it (map * 1000 + id)')
        T['bag'] = self.table('bag', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'}, [{'table': 'items', 'first': 0, 'many': len(T['items']['rows']), 'most': 99}],
                              "the bag of the format's provider items: every row of the table items has a place, by its own number; 99 of one (from play: the routine that adds an item is not read)")
        T['starting_bag'] = self.table('starting_bag', {'slot': 'u16', 'number': 'u16', 'count': 'u8'}, [],
                                       "a new game's bag is not read for this game: no row is written, which does not say that the bag is empty")
        return T

    def cells(self, name):
        """(picture of the k-th cell, how many) of a sheet of 56 x 56 cells, nine a row, whose figures stand on row 52; None where the sheet is no such one. Asked for a cell it notes
        how many dots reach out of a cell of a character's sheet (`self.lost`: an arm or a hat, up to four rows)."""
        import legends_figures
        with open(self.path(name), 'rb') as f: rgba, w, h = legends_figures.picture(f.read())
        if w != 512 or h < FIGURE: return None, 0
        def cell(k):
            picture, lost = module_pictures.fitted(module_pictures.cut((w, h, rgba), FIGURE * (k % 9), FIGURE * (k // 9), FIGURE, FEET))
            if lost: self.lost[name, k] = lost
            return picture
        self.lost = getattr(self, 'lost', {}); return cell, 9 * (h // FIGURE)

    def character(self, who, figure=None):
        """The sheet of a member (module_pictures.py): fldchr10 to 14 hold the field and, from the fifth row on, the battle without a job; in a job (`figure`, 15 to 39) the battle comes from
        fldchrFIGURE_WHO. Which cell belongs to which animation say the records 0 and 1 of btlanm_sp.dat, by the numbers Dimensions uses too [HIGH]; who has fallen is always shown without a job."""
        own, n = self.cells('fldchr%d_0.dat' % (10 + who)); poses = {cell: own(k) for cell, k in FIELD.items()}; poses.update({cell: own(36 + k) for cell, k in FIGHTS.items()})
        if figure is not None: job, _n = self.cells('fldchr%d_%d.dat' % (figure, who)); poses.update({cell: job(k) for cell, k in FIGHTS_JOB.items()})
        return module_pictures.sheet(poses, [own(k) for k in range(9, 36) if k not in FIELD.values()])

    def person(self, name):
        """The sheet of anybody else whose first nine cells are a walk, or None."""
        cell, n = self.cells(name)
        if not cell or any(module_pictures.empty(cell(k)) for k in range(9)): return None
        more = [c for c in (cell(k) for k in range(9, n) if k not in FIELD.values()) if not module_pictures.empty(c)]; poses = {k: cell(v) for k, v in FIELD.items() if v < n}
        if len(more) > 20 or any(k[0] == name for k in self.lost):            # larger than a cell of 48 dots: the sheet stays as it is
            for k in [k for k in self.lost if k[0] == name]: del self.lost[k]
            return None
        return module_pictures.sheet(poses, more, battle=False)

    def manifest(self, tables, start=None):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy V (Android)', 'author': 'built by tools/ff5_module.py from the owner\'s own files', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)], 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only):
        import legends_figures, ff4_psp_media, module_check
        made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        def picture(src, kind_, name):
            with open(self.path(src), 'rb') as f: rgba, w, h = legends_figures.picture(f.read())
            with open(os.path.join(folder(kind_), name + '.png'), 'wb') as f: f.write(ff4_psp_media.png(w, h, bytes(rgba)))
        files = sorted(os.listdir(self.d)); numbered = lambda pattern: [(f, m.groups()) for f in files for m in [re.match(pattern, f)] if m]
        os.makedirs(out, exist_ok=True); T = self.tables(); begin = None
        if 'maps' in only:
            made.update({'maps': 0, 'tilesets': 0, 'squares': 0, 'squares closed': 0, 'squares half closed': 0, 'starts moved': 0}); name_of = {row['number']: row['map'] for row in T['maps']['rows']}; sheets = set()
            with open(os.path.join(folder('tilesets'), ff5_android_people.CHESTS + '.png'), 'wb') as f: f.write(ff4_psp_media.png(*self.dwellers.chest_sheet()))
            for n, info, layers, floors, _events in self.maps():
                name = name_of.get(n)
                if not name: continue
                w, h = info['width'], info['height']; names = []; place = {}
                for k, q in enumerate(info['chip_slots']):                      # a map may name one sheet in both of its places
                    if q['mc'] >= 0 and os.path.isfile(self.path('mc%d_%d.dat' % (q['mc'], q['variant']))):
                        t = 'sheet-%d-%d' % (q['mc'], q['variant'])
                        if t not in names: names.append(t)
                        place[k] = names.index(t)
                if not names: name_of[n] = ''; continue
                own = [c for c in T['chests']['rows'] if c['closed'] and T['maps']['rows'][c['map']]['number'] == n]
                if own:
                    for c in own: c['closed'] += 256 * len(names); c['opened'] += 256 * len(names) if c['opened'] else 0
                    names.append(ff5_android_people.CHESTS); made['chests seen closed'] = made.get('chests seen closed', 0) + len(own)
                for t in names:
                    if t == ff5_android_people.CHESTS: continue
                    if t not in sheets: picture('mc' + t[6:].replace('-', '_') + '.dat', 'tilesets', t); sheets.add(t)
                rows, closed, half, _walk = self.walls(info, layers, floors); s = info['spawn']; free = [(abs(x - s['x']) + abs(y - s['y']), y, x) for y in range(h) for x in range(w) if rows[y][x] == '.']
                if not free: rows = ['.' * w] * h; free = [(0, min(max(s['y'], 0), h - 1), min(max(s['x'], 0), w - 1))]; closed = 0
                _far, y0, x0 = min(free); made['starts moved'] += (x0, y0) != (s['x'], s['y']); order = sorted(layers)
                one = {'map': name, 'size': [w, h], 'dots': 32, 'sheets': names,
                       'layers': [{'under': k <= info['front_layer'], 'tiles': [[(lambda v: place[v & 255] * 256 + (v >> 8) if v & 255 in place else 0)(layers[k][y * w + x]) for x in range(w)] for y in range(h)]} for k in order],
                       'walls': rows, 'start': {'x': x0, 'y': y0, 'facing': ('up', 'right', 'down', 'left')[s['dir'] & 3]}}
                if not any(l['under'] for l in one['layers']): one['layers'][0]['under'] = True
                module_check.map_written(name, one, out)
                with open(os.path.join(folder('maps'), name + '.json'), 'w', encoding='utf-8') as f: json.dump(one, f, separators=(',', ':'))
                with open(os.path.join(folder('maps'), name + '.map'), 'wb') as f: f.write(module_check.map_pack(one))
                made['maps'] += 1; made['squares'] += w * h; made['squares closed'] += closed; made['squares half closed'] += half
            made['tilesets'] = len(sheets)
            for row in T['maps']['rows']: row['map'] = name_of.get(row['number']) or ''
            towns = [row['map'] for row in T['maps']['rows'] if row['map'] and row['number'] < 100000 and row['lead'] >= 5 and 20 <= row['width'] <= 64]
            begin = next((row['map'] for row in T['maps']['rows'] if row['map'] and row['name'] == 'Tule' and row['number'] < 100000), None) or (towns[0] if towns else None)
        else:
            for row in T['maps']['rows']: row['map'] = ''
            for c in T['chests']['rows']: c['closed'] = c['opened'] = 0
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            for i, n in enumerate(self.people):
                module_pictures.write(os.path.join(folder('figures'), n + '.png'), self.character(i))
            for n, make in self.dwellers.make.items(): module_pictures.write(os.path.join(folder('figures'), n + '.png'), make())
            made['figures of people and things'] = len(self.dwellers.make)
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('Final Fantasy V as a game module, built from your own copy of the Android game.\nIt is your game: keep it on your machine and give it to nobody.\n')
            made['tables'] = len(T)
        if 'monsters' in only:
            for f, (n, v) in numbered(r'mon(\d+)_(\d+)\.dat$'): picture(f, 'monsters', self.models.get(int(n), 'unnamed-%s' % n) if v == '0' else 'unnamed-%s-%s' % (n, v))
            made['monsters'] = len(numbered(r'mon(\d+)_(\d+)\.dat$'))
        if 'faces' in only:
            for f, (n,) in numbered(r'face(\d+)_0\.dat$'): picture(f, 'faces', self.people[int(n)] if int(n) < 5 else 'unnamed-%s' % n)
            made['faces'] = len(numbered(r'face(\d+)_0\.dat$'))
        if 'figures' in only:
            jobs = {row['unknown_10']: slug(row['name'], i, set()) for i, row in enumerate(T['jobs']['rows']) if 15 <= row['unknown_10'] <= 39}     # the job's figure: byte 0 of its record
            made['figures'] = len(self.people); made['members in a job'] = made['people as sheets of a character'] = 0
            for f, (n, v) in numbered(r'fldchr(\d+)_(\d+)\.dat$'):
                n, v = int(n), int(v); made['figures'] += 1
                if n in jobs and v < 5: module_pictures.write(os.path.join(folder('figures'), '%s-%s.png' % (self.people[v], jobs[n])), self.character(v, n)); made['members in a job'] += 1; continue
                who = None if 10 <= n <= 14 and not v else self.person(f)
                if who: module_pictures.write(os.path.join(folder('figures'), 'unnamed-%d-%d.png' % (n, v)), who); made['people as sheets of a character'] += 1
                elif not (10 <= n <= 14 and not v): picture(f, 'figures', 'unnamed-%d-%d' % (n, v))
            made['poses cut at the edge'] = len(self.lost); made['dots lost there'] = sum(self.lost.values())
        if 'backdrops' in only:
            for f, (n, v) in numbered(r'btlbg(\d+)_(\d+)\.dat$'): picture(f, 'backdrops', 'unnamed-%s-%s' % (n, v))
            made['backdrops'] = len(numbered(r'btlbg(\d+)_(\d+)\.dat$'))
        for what, bank, where in (('music', 0, 'music'), ('sounds', 1, 'sounds'), ('sounds', 2, 'sounds')):
            if what not in only: continue
            for f, (n,) in numbered(r'snd%d_(\d+)\.dat$' % bank):
                with open(self.path(f), 'rb') as q: b = q.read()
                at = b.find(b'OggS')
                if at < 0: continue
                with open(os.path.join(folder(where), (self.song_files.get(int(n), 'unnamed-%s' % n) if bank == 0 else ('unnamed-%s' if bank != 1 else 'jingle-%s') % n) + '.ogg'), 'wb') as q: q.write(b[at:])
                made[what] = made.get(what, 0) + 1
        if 'tables' in only:
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, begin if begin and os.path.isfile(d('maps', begin + '.json')) else None), f, ensure_ascii=False, indent=1)
            _m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(_m))   # the card FFSeraph reads
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return made


def check(folder):
    """Build the tables and maps into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Android(folder); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps', 'music')); _m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'magic', 'jobs', 'formations', 'maps', 'songs', 'shops')}
        judged = module_pictures.judged(out, 5); every = module_pictures.judged(out); here = [p for p in tables['people']['rows'] if p['there']]; people = len(here), sum(p['moves'] for p in here), sum(bool(p['says']) for p in here), sum(p['over'] for p in here); walked = Counter()
        for n, info, layers, floors, events in b.maps():                           # who is talked to stands on a free square of the layer walked
            if not layers or info['width'] >= 200 or n % 100000 >= 9999: continue
            rows, _c, _h, walk = b.walls(info, layers, floors)
            for e in events:
                r = e['record']
                if struct.unpack_from('>H', r, 0x2D)[0] and r[10] == 1 and r[0x30] == walk and r[2] < info['width'] and r[3] < info['height']: walked['people'] += 1; walked['on a free square'] += rows[r[3]][r[2]] == '.'
    share = made['squares closed'] / made['squares']
    return [('the checker of the format reads the module and finds nothing wrong', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables; every monster but the empty first has a picture, every song a title or its number', (T['monsters'], T['items'], T['magic'], T['jobs'], T['formations'], T['maps'], T['texts'], T['songs'], T['characters']) == (503, 300, 571, 27, 639, 582, 4155, 67, 5)
             and sum(bool(r['picture'] or r['figure_picture']) for r in tables['monsters']['rows']) >= 495 and T['people'] > 3000 and T['exits'] > 1500 and T['chests'] > 300, {**T, 'monsters with a picture': sum(bool(r['picture'] or r['figure_picture']) for r in tables['monsters']['rows']), 'songs with a title': sum(bool(r['name']) for r in tables['songs']['rows'])}),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 384, 'items': 215, 'magic': 175, 'jobs': 22, 'formations': 512, 'maps': 449, 'songs': 27, 'shops': 50}, lead),
            ('maps written as they are, with walls from the chips of the layer walked', made['maps'] >= 570 and 0.3 < share < 0.8, (made['maps'], made['tilesets'], round(share, 3), made['squares half closed'], made['starts moved'])),
            ('people, things and chests in the columns every module shares: who is there in a new game, who walks, who says something; every picture of theirs on a sheet; chests seen closed', people == (2218, 165, 409, 159) and T['talk'] == 535 and every.get('sheets') == every.get('laid out as Dimensions\'') == T['figures'] == 388 and made['chests seen closed'] == 328, (people, T['talk'], every, made['chests seen closed'])),
            ('people one talks to stand on free squares (those behind counters do not)', walked['people'] > 800 and walked['on a free square'] / walked['people'] > 0.85, dict(walked)),
            ('the sheets of the members are laid out as Dimensions\' own, every cell of walk and battle filled, and nobody stands in a stride', judged.get('sheets', 0) == judged.get('laid out as Dimensions\'') == judged.get('with every cell of walk and battle') and judged.get('feet further apart in the step to the side', 0) == judged['sheets'], judged)]
