#!/usr/bin/env python3
"""Final Fantasy IV as a game module (`module/1`): the recipe, and the builder that follows it on the owner's machine.

  python3 -B tools/ff4_module.py --plan                               # the recipe: every table, column and folder, and where each comes from
  python3 -B tools/ff4_module.py --root ROOT --out DIR/modules/ff4    # build the module from the owner's files (never inside a repository)
  python3 -B tools/ff4_module.py --gba ROM.gba --out DIR/modules/ff4 --only tables,monsters
  python3 -B tools/ff4_module.py --root ROOT --check                  # build the tables in memory, run the format's checker over them

Built from Final Fantasy IV Advance (USA): its tables hold every row of the cartridge under the cartridge's numbers and add its own behind
them, and its words are English. Every table carries a column `lead`: the row's number in the Japanese Super Famicom cartridge
(data/ff4_concord.json), so that maps, scenes and saves of any other version can be carried over by number. Files are named as the game
names things (docs/modules/format.md): a monster by its name, a song by its title; what the game does not name says so and keeps its number.

The module is the owner's game: it stays on his machine and is never committed. This file holds no word, number or picture of the game.
What it does not build yet: maps, scenes and texts (their packed forms are fixed with the modules' milestone M3) and songs as Ogg (they are
written as MIDI). Evidence and state: docs/games/ff4-module.md. Standard library only.
"""
import argparse, glob, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
EDITION = {'game': 'ff4', 'edition': 'gba-usa'}
KINDS = ('tables', 'monsters', 'faces', 'figures', 'backdrops', 'music')
#: module table: (tables of data/ff4_gba.json whose rows are laid side by side, kind of name, kind of the concordance)
PLAIN = {'monsters': (('monsters', 'monster_drops', 'monster_elements'), 'monsters', 'monsters'),
         'items': (('items', 'equipment_effects'), 'items', 'items'),
         'equipment': (('equipment',), None, 'items'),
         'spells': (('spells',), 'spells', 'spells'),
         'characters': (('members',), 'members', 'characters')}
RULESET = {'name': 'ff4', 'party': {'active': 5, 'reserve': 9, 'parties': 1}, 'turns': 'ff4-atb', 'growth': ['ff4-levels'], 'abilities': ['ff4-magic'],
           'resources': ['mp', 'things'], 'equipment': 'ff4-equipment', 'battle': 'ff4-battle', 'monsters': 'ff4-ai',
           'menus': ['things', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats'], 'look': 'ffseraph'}
LEVEL = ('unknown_0', 'unknown_1', 'unknown_2', 'unknown_3', 'exp', 'strength', 'agility', 'vitality', 'wisdom', 'will')
PLAN = """The recipe of the module `ff4` (source: Final Fantasy IV Advance, USA; rows keep the game's numbers)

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
  songs                 name, file; lead (the song of the cartridge with the same melody)
monsters/NAME.png       pictures 0 to 282 by the monster's name; changed forms, summons and parts as unnamed-NUMBER
faces/NAME.png          a sheet of the twelve faces of each character
figures/NAME-battle.png the fifteen poses of each character in battle; figures/unnamed-NUMBER.png the walking figures (the game names none)
backdrops/unnamed-N.png the 22 grounds of battle
music/NAME.mid          songs by their title in the game's own list, else by the makers' name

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


class Builder:
    def __init__(self, rom):
        import ff4_gba_media, ff4_concord
        self.r = ff4_gba_media.Media(rom); self.c = ff4_concord.Concord(); self.names = {}
        self.source = lambda where: {**EDITION, 'from': where}

    def lead(self, what, n):
        v = self.c.back(what, n, 'gba-usa'); return -1 if v is None else v

    def table(self, name, columns, rows, where):
        """A table as written. `columns`: {name: kind}, or None to work the kinds of plain numbers out."""
        kinds = dict(columns or {})
        for k in rows[0] if rows else ():
            if k not in kinds: kinds[k] = kind([row[k] for row in rows])
        return {'table': name, 'source': self.source(where), 'columns': kinds, 'rows': rows}

    def named(self, what, count):
        """{row: file name} of a kind of thing, once."""
        if what not in self.names:
            taken = set(); self.names[what] = [slug(self.r.name(what, i), i, taken) for i in range(count)]
        return self.names[what]

    def tables(self):
        r = self.r; T = {}
        for name, (parts, names, concord) in PLAIN.items():
            n = min(r.count(p) for p in parts); rows = []; files = self.named(names, n) if names else None
            for i in range(n):
                row = {}
                if names: row['name'] = r.name(names, i) or ''
                if name == 'monsters': row['picture'] = files[i] + '.png'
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
        T['songs'] = self.table('songs', {'name': 'text', 'file': 'text'}, [{'name': n, 'file': f + '.mid', 'number': i, 'lead': self.lead('songs', i)} for i, n, f in self.songs()], 'the songs from 151 on, song_names')
        return T

    def songs(self):
        """[(number, title, file name)] of the songs that have notes."""
        taken = set(); out = []
        for i in range(self.r.MUSIC, self.r.NSONGS):
            if self.r.song(i)[4]: n = self.r.song_name(i) or ''; out.append((i, n, slug(n, i, taken)))
        return out

    def manifest(self, tables):
        return {'format': 'module/1', 'id': 'ff4', 'title': 'Final Fantasy IV', 'author': 'built by tools/ff4_module.py from the owner\'s cartridge', 'version': '1', 'saves': 1, 'local': True,
                'sources': [dict(EDITION)], 'ruleset': RULESET, 'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0]}}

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


def check(rom):
    """Build the tables into a folder of their own, run the format's checker, pack and read back. [(what, ok, said)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'modules', 'ff4'); b = Builder(rom); made = b.write(out, ('tables',)); m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: packed = f.read()
        back = module_check.same(tables, module_check.read(packed)); T = {k: len(t['rows']) for k, t in tables.items()}
        lead = {k: sum(row['lead'] >= 0 for row in tables[k]['rows']) for k in ('monsters', 'items', 'spells', 'characters', 'formations', 'songs')}
        names = b.named('monsters', 283)
    return [('the checker of the format finds nothing wrong with the module', True, made),
            ('the packed tables read back the same', back is True, len(packed)),
            ('rows of the tables', T == {'monsters': 283, 'items': 325, 'equipment': 230, 'spells': 308, 'characters': 15, 'levels': T['levels'], 'spell_lists': T['spell_lists'], 'spells_learned': T['spells_learned'], 'formations': 751, 'shops': 46, 'songs': T['songs']}, T),
            ('rows that name their number in the Japanese cartridge', lead == {'monsters': 224, 'items': 256, 'spells': 176, 'characters': 14, 'formations': 512, 'songs': 49}, lead),
            ('every monster has a file name of its own', len(set(names)) == 283 and all(re.match(r'^[a-z0-9][a-z0-9-]*$', n) for n in names), len(set(names)))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root'); ap.add_argument('--gba'); ap.add_argument('--out'); ap.add_argument('--only', default=','.join(KINDS))
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.plan: print(PLAN); return 0
    rom = a.gba or next(iter(sorted(glob.glob(os.path.join(a.root or '', 'Analysis', 'ff4', 'gba', '*.gba')))), None)
    if not rom: ap.error('Final Fantasy IV Advance is needed: --gba ROM or --root ROOT')
    if a.check:
        bad = 0
        for what, ok, said in check(rom): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    if not a.out: ap.error('--out DIR/modules/ff4 is needed')
    inside = os.path.abspath(a.out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    only = [k for k in a.only.split(',') if k in KINDS]
    for k, v in Builder(rom).write(a.out, only).items(): print('%-10s %d' % (k, v))
    return 0


if __name__ == '__main__': sys.exit(main())
