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

What it does not build yet: maps, scenes and texts (their packed forms are fixed with the modules' milestone M3) and songs as Ogg (they are
written as MIDI). Evidence and state: docs/games/ff4-module.md. Standard library only.
"""
import argparse, glob, json, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
EDITION = {'game': 'ff4', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'backdrops', 'tilesets', 'music')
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
  maps                  name (the place), map (the name its file will bear); lead
  songs                 name, file; lead (the song of the cartridge with the same melody)
  texts                 en; lead (the message of the cartridge, in the one row of numbers of tools/ff4_events.py); the row is the number scripts use
monsters/NAME.png       pictures 0 to 282 by the monster's name; changed forms, summons and parts as unnamed-NUMBER
faces/NAME.png          a sheet of the twelve faces of each character
figures/NAME-battle.png the fifteen poses of each character in battle; figures/unnamed-NUMBER.png the walking figures (the game names none)
backdrops/unnamed-N.png the 22 grounds of battle
music/NAME.mid          songs by their title in the game's own list, else by the makers' name

`ff4-psp` (--look psp): the same tables; monsters/NAME.png from the PSP disc's pictures of the same number; songs: name, file, file_old (the
Super Famicom style, where the disc has it), number (the song of Advance), lead, loop_first, loop_last; music/NAME.ogg and NAME-sfc.ogg;
texts: en, fr, ja from the disc's text that the same command of the same script shows, psp (its number there, or -1 and Advance's English).
faces/NAME.png (one face), figures/NAME-battle.png (the sheet of the member in battle), figures/unnamed-N.png (the walking figure N of
Advance's people: the disc's fChara_N+1), backdrops/unnamed-N.png, tilesets/NAME.png (the sheets of tiles under the disc's own names); maps:
map is the disc's own name of the map, place the file that holds its tiles. The maps themselves are not built yet.

Column names are those of data/ff4_gba.json; a field without a name there is unknown_N. Not built yet: maps/, tilesets/, scenes/, texts/,
effects/, icons/, sounds/, the card ffseraph-game.txt; songs as Ogg.
"""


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
    def __init__(self, rom, psp=None):
        import ff4_gba_media, ff4_concord
        self.r = ff4_gba_media.Media(rom); self.c = ff4_concord.Concord(); self.names = {}; self.psp = None; self.id = 'ff4-advance'
        if psp:
            import ff4_psp
            self.psp = ff4_psp.Archive(psp); self.id = 'ff4-psp'; self.ogg = shutil.which('ffmpeg')
        self.source = lambda where: {**EDITION, 'from': where}

    def lead(self, what, n):
        v = self.c.back(what, n, 'gba-usa'); return -1 if v is None else v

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
                if name == 'characters': row['face'] = files[i] + '.png'; row['fighter'] = files[i] + '-battle.png'
                if name == 'equipment': row['item'] = i
                for p in parts: row.update({plain(k): v for k, v in r.row(p, i).items()})
                if concord: row['lead'] = self.lead(concord, i)
                rows.append(row)
            text = {'name': 'text', 'picture': 'text', 'face': 'text', 'fighter': 'text', 'item': 'ref:items'}
            T[name] = self.table(name, {k: v for k, v in text.items() if rows and k in rows[0]}, rows, ', '.join(parts) + ' of data/ff4_gba.json')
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
            row = {'name': place, 'map': slug(own, m, taken) if own else slug('%s %d' % (place or 'unnamed', m), m, taken), 'lead': self.lead('maps', m)}
            if self.psp: row['place'] = scenes.get(m, '').split('/')[0]
            rows.append(row)
        T['maps'] = self.table('maps', {'name': 'text', 'map': 'text', 'place': 'text'} if self.psp else {'name': 'text', 'map': 'text'}, rows,
                               'the maps of Advance; name: the place as the game writes it; map: the name its file will bear' + ('; place: the file of the PSP disc that holds its tiles and figures (data/ff4_psp.json)' if self.psp else ''))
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
        if self.psp:
            end = '.ogg' if self.ogg else '.at3'
            rows = [{'name': title, 'file': f + end, 'file_old': f + '-sfc' + end if old else '', 'number': number, 'lead': lead, 'loop_first': first, 'loop_last': last} for _made, title, f, old, number, lead, first, last in self.songs_psp()]
            T['songs'] = self.table('songs', {'name': 'text', 'file': 'text', 'file_old': 'text'}, rows, 'the files of sound/ and sound/SFC/ of the PSP disc; number: the song of Advance with the same name of its makers')
            T['songs']['source'] = {'game': 'ff4', 'edition': 'psp-usa', 'from': T['songs']['source']['from']}
        else: T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': n, 'file': f + '.mid', 'number': i, 'lead': self.lead('songs', i)} for i, n, f in self.songs()], 'the songs from 151 on, song_names')
        return T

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
            v = made.get(name, -1); title = self.r.song_name(v) if v >= 0 else ''; title = '' if title == name else title
            lead = self.c.back('songs', name, 'psp-usa'); first, last = loop(a.file('sound/%s.at3' % name))
            out.append((name, title, slug(title or name, 0, taken), name in old, v, -1 if lead is None else lead, first, last))
        return out

    def songs(self):
        """[(number, title, file name)] of the songs that have notes."""
        taken = set(); out = []
        for i in range(self.r.MUSIC, self.r.NSONGS):
            if self.r.song(i)[4]: n = self.r.song_name(i) or ''; out.append((i, n, slug(n, i, taken)))
        return out

    def manifest(self, tables):
        return {'format': 'module/1', 'id': self.id, 'title': 'Final Fantasy IV (%s)' % ('as on PSP' if self.psp else 'as on Advance'), 'author': 'built by tools/ff4_module.py from the owner\'s own files', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)] + ([{'game': 'ff4', 'edition': 'psp-usa'}] if self.psp else []), 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0]}}

    def write(self, out, only):
        import ff4_gba_media as M, module_check
        r = self.r; made = {}; d = lambda *p: os.path.join(out, *p)
        def folder(name): os.makedirs(d(name), exist_ok=True); return d(name)
        os.makedirs(out, exist_ok=True); T = self.tables()
        if 'tables' in only:
            folder('tables')
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T), f, ensure_ascii=False, indent=1)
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
                        if self.ogg: subprocess.run([self.ogg, '-hide_banner', '-loglevel', 'error', '-y', '-i', 'pipe:0', '-c:a', 'libvorbis', '-q:a', '5', target + '.ogg'], input=b, check=True)
                        else:
                            with open(target + '.at3', 'wb') as h: h.write(b)
                        made['music'] += 1
            people = self.named('members', r.count('members'))
            def inner(path, pattern):
                u = self.psp.file(path)
                for n, _kind, at, size in ff4_psp.contents(u):
                    m = re.match(pattern, n)
                    if m: yield int(m.group(1)), P.tim2(u[at:at + size])
            def put(kind, name, pic, keyed=False):
                dots = pic.rgba()
                if keyed and all(dots[k] == 255 for k in range(3, len(dots), 4)):   # a sheet on one flat colour (its first dot): that colour is made clear
                    key = bytes(dots[:4]); dots = b''.join(b'\0\0\0\0' if dots[k:k + 4] == key else dots[k:k + 4] for k in range(0, len(dots), 4))
                with open(os.path.join(folder(kind), name + '.png'), 'wb') as f: f.write(P.png(pic.w, pic.h, dots))
                made[kind] = made.get(kind, 0) + 1
            if 'faces' in only:                                               # face_4_NN: NN is the row of Advance's members (the first fifteen looked at); the rest belong to the Interlude
                for i, pic in inner('data/menu/menu_common_4.lzs', r'face_4_(\d+)\.tm2$'): put('faces', people[i] if i < len(people) else 'unnamed-%d' % i, pic)
            if 'figures' in only:
                for i, pic in inner('data/battle/BattleFF4Char.lzs', r'bchara_4_(\d+)\.tm2$'): put('figures', (people[i] if i < len(people) else 'unnamed-%d' % i) + '-battle', pic, True)
            if 'backdrops' in only:                                           # bb_NN: the ground of battle NN of Advance (four of the 22 looked at beside each other)
                for i in range(1, 23):
                    for _n, pic in inner('data/battle/bg/bb_%02d.lzs' % i, r'bb_(\d+)\.tm2$'): put('backdrops', 'unnamed-%d' % i, pic)
            if 'figures' in only or 'tilesets' in only:                       # the files of the places: sheets of tiles under the game's names, walking figures fChara_N
                seen = {}; again = 0
                for path in sorted(p for p in self.psp.files if p.startswith('data/CN_') and p.endswith('.lzs')):
                    walkers = path.endswith('_char.lzs')
                    if not ('figures' if walkers else 'tilesets') in only: continue
                    u = self.psp.file(path)
                    for n, _kind, at, size in ff4_psp.contents(u) or ():
                        if not n.lower().endswith('.tm2'): continue
                        b = u[at:at + size]; m = re.match(r'fChara_(\d+)\.tm2$', n)
                        if walkers and not m: continue
                        name = 'unnamed-%d' % (int(m.group(1)) - 1) if walkers else slug(n[:-4], 0, set())        # fChara_N is figure N - 1 of Advance's people
                        if name in seen:
                            again += seen[name] != hash(b); continue
                        seen[name] = hash(b); put('figures' if walkers else 'tilesets', name, P.tim2(b))
                made['same name, other picture'] = again
            only = [k for k in only if k == 'tables']
        if 'monsters' in only:
            names = self.named('monsters', r.count('monsters')); taken = set(names)
            for i in range(r.count('pictures')): M.save(folder('monsters'), (names[i] if i < len(names) else slug('', i, taken)) + '.png', *r.monster(i))
            made['monsters'] = r.count('pictures')
        people = self.named('members', r.count('members'))
        if 'faces' in only:
            for i, n in enumerate(people): M.sheet(os.path.join(folder('faces'), n + '.png'), [r.face(i, k) for k in range(12)], 12)
            made['faces'] = len(people)
        if 'figures' in only:
            for i, n in enumerate(people): M.sheet(os.path.join(folder('figures'), n + '-battle.png'), [r.fighter(i, k) for k in range(15)], 15)
            F = r.figures()
            for k in range(len(F)): c, pal = r.figure(k); M.sheet(os.path.join(folder('figures'), 'unnamed-%d.png' % F[k][0]), [(x, pal) for x in c], 8)
            made['figures'] = len(people) + len(F)
        if 'backdrops' in only:
            for i in range(1, 23): M.save(folder('backdrops'), 'unnamed-%d.png' % i, *r.scene(i), False)
            made['backdrops'] = 22
        if 'music' in only:
            for i, _n, f in self.songs():
                with open(os.path.join(folder('music'), f + '.mid'), 'wb') as h: h.write(r.song_midi(i))
            made['music'] = len(self.songs())
        if 'tables' in only:
            m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            made['packed'] = os.path.getsize(d('tables.ffmd'))
        return made


def check(rom, psp=None):
    """Build the tables into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(rom, psp); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables',)); m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'spells', 'characters', 'formations', 'maps', 'songs', 'texts')}
        names = b.named('monsters', 283)
    return [('the checker of the format finds nothing wrong with the module', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', T == {'monsters': 283, 'items': 325, 'equipment': 230, 'spells': 308, 'characters': 15, 'levels': T['levels'], 'spell_lists': T['spell_lists'], 'spells_learned': T['spells_learned'], 'formations': 751, 'shops': 46, 'maps': 499, 'songs': 95 if psp else 69, 'texts': 6287}, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 224, 'items': 256, 'spells': 176, 'characters': 14, 'formations': 512, 'maps': 306, 'songs': 44 if psp else 49, 'texts': 1136}, lead),
            ('every monster has a file name of its own', len(set(names)) == 283 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names)))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--gba'); ap.add_argument('--psp', help='the PSP disc (.chd) or the folder with PAC0.BIN and PAC1.BIN'); ap.add_argument('--look', choices=('advance', 'psp'), default='advance')
    ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.plan: print(PLAN); return 0
    rom = a.gba or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff4', 'gba', '*.gba')))), None)
    if not rom: ap.error('Final Fantasy IV Advance is needed: --gba ROM or --root ROOT')
    psp = None
    if a.look == 'psp':
        folder = os.path.join(a.root or '', 'Analysis', 'ff4', 'psp'); psp = a.psp or (folder if os.path.isfile(os.path.join(folder, 'PAC0.BIN')) else next(iter(sorted(glob.glob(os.path.join(folder, '*.chd')))), None))
        if not psp: ap.error('the PSP disc is needed: --psp DISC or --root ROOT')
    if a.check:
        bad = 0
        for what, ok, said in check(rom, psp): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/ff4-advance or DIR/modules/ff4-psp is needed')
    inside = os.path.abspath(a.out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    only = [k for k in a.only.split(',') if k in KINDS]
    for k, v in Builder(rom, psp).write(a.out, only).items(): print('%-10s %d' % (k, v))
    return 0


if __name__ == '__main__': sys.exit(main())
