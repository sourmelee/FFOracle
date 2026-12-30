#!/usr/bin/env python3
"""The six Pixel Remasters as game modules of FFSeraph (format module/1, docs/modules/format.md): one builder for all, since they are one engine. Page: docs/games/pr-module.md.

  python3 -B tools/pr_module.py --plan                                          what a module takes from where
  python3 -B tools/pr_module.py GAME_FOLDER --check                             tables, figures and maps built into a folder of their own, checked, thrown away
  python3 -B tools/pr_module.py GAME_FOLDER --modules DIR/modules               the module, in its own folder there (ff1-pixel to ff6-pixel); or --out DIR/modules/ff1-pixel
  ... --only tables,maps --languages en,ja --songs 5                            some kinds only: tables, maps, figures, monsters, faces, icons, music (needs ffmpeg); --songs: only so many

GAME_FOLDER is a Pixel Remaster, Steam or Android. The module is the owner's game: it is written outside every repository and never given on. Standard library only, read-only."""
import argparse, collections, functools, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_game, pr_media, pr_moving, pr_concord  # noqa: E402
import module_people, module_pictures, module_ways
from ff4_module import kind, slug  # noqa: E402

FACINGS = 'WalkB', 'Default', 'WalkL', 'WalkR'  # up, down, left, right
#: cell of a character's sheet: the makers' names of the sprite that shows it, the first that is there. In I to V one waits for battle in Default, in VI (whose Default looks to the player) in Idle; looked at [HIGH]
FIELD = {'fallen forward': ('fall_00', 'down_00', 'downl_00'), 'waves': ('righthandup_01', 'handup_01'), 'waves wide': ('righthandup_00', 'handup_00'), 'eyes shut': ('closeeyes_00', 'lookdown_00')}
FIGHTS = {'waits': ('idle_00', 'default_00'), 'guards': ('ready_00',), 'strides': ('rightattack_00',), 'strikes': ('rightattack_01', 'rightattack_00'), 'kneels': ('dying_00',), 'is hit': ('damage_00',),
          'chants': ('skillready_00',), 'chants on': ('skillready_01',), 'arm raised': ('leftattack_00',), 'cheers': ('win_00',), 'lies': ('down_00',), 'walks on': ('leftattack_01', 'walkl_02')}
KINDS = ('tables', 'maps', 'figures', 'monsters', 'faces', 'icons', 'music')
RES = 'Assets/GameAssets/Serial/Res/'
GAMES = {1: 'FINAL FANTASY', 2: 'FINAL FANTASY II', 3: 'FINAL FANTASY III', 4: 'FINAL FANTASY IV', 5: 'FINAL FANTASY V', 6: 'FINAL FANTASY VI'}
PARTY = {1: (4, 0, 1), 2: (4, 5, 1), 3: (4, 0, 1), 4: (5, 7, 1), 5: (4, 1, 1), 6: (4, 10, 3)}
#: the providers of each game's own rules; those of 3, 5 and 6 are still the ones that the modules of the first versions name, whose tables are others: each gets its own (ff4-pixel-...) when it is built
RULES = {1: ('ff1-rounds', 'ff1-levels', 'ff1-magic', 'ff1-equipment', 'ff1-battle', 'ff1-ai'), 2: ('ff2-rounds', 'ff2-use', 'ff2-magic', 'ff2-equipment', 'ff2-battle', 'ff2-ai'), 3: ('ff3-rounds', 'ff3-levels', 'ff3-jobs', 'ff3-equipment', 'ff3-battle', 'ff3-ai'),
         4: tuple('ff4-pixel-' + k for k in ('atb', 'levels', 'magic', 'equipment', 'battle', 'ai')), 5: ('ff5-atb', 'ff5-levels', 'ff5-jobs', 'ff5-equipment', 'ff5-battle', 'ff5-ai'), 6: ('ff6-atb', 'ff6-levels', 'ff6-espers', 'ff6-equipment', 'ff6-battle', 'ff6-ai')}
MENUS = ['items', 'magic', 'equipment', 'status', 'order', 'config', 'save', 'cheats']
START = {1: 'Map_20020', 2: 'Map_20010', 3: 'Map_20010', 4: 'Map_20011_1', 5: 'Map_20020', 6: 'Map_20010'}
#: a value of the collision layer -> the sides of a square that stay open (1 up, 2 down, 4 left, 8 right). ``MapConstants/CollisionId``: the value names the solid part of the square; the game sends a ray from the middle of one square to the middle of the next
SIDES = {0: '.', 1: '#', 2: 'e', 3: '7', 4: 'd', 5: 'b', 6: 'c', 7: '3', 8: '5', 9: '9', 10: 'a', 11: '6', 12: '.', 13: '.'}
LEVELS = ('Bottom', 'Ground', 'Upper')
STANDS, WAYS, CHEST, PEOPLE, EVENTS, POINT, PLAYED, AREA, RELAY = (0, 6, 17), 3, 7, (6, 17), (2, 8, 9, 28, 30), 0, 1, 13, 16
FACING = {1: 0, 2: 3, 4: 1, 8: 2}          # the game's bits (1 north, 2 east, 4 south, 8 west) -> up 0, down 1, left 2, right 3
#: move_speed_id -> steps of the game (30 a second) a square; the player's own is 6 [HIGH: seconds a square 0.24, half 0.48, double 0.12, a quarter 0.96, four times 0.06, an eighth 1.92, one and a half 0.16, in ``FieldEntityConstants``; others go like the player]
PACES = {1: 12, 2: 3, 3: 24, 4: 2, 5: 48, 6: 4}
#: move_interval_id -> steps of the game they stand between two squares, on average [HIGH: 3.15 seconds, half, double, three times; times 0.8 to 1.2 by lot, ``FieldNonPlayerAreaMoveController``]
PAUSES = {0: 1, 2: 47, 3: 189, 4: 284}
PLAN = """A module of a Pixel Remaster (ff1-pixel ... ff6-pixel). Source: the game's own files, Steam or Android, and nothing else.

  tables/  every table of the game (91 to 96), column for column; the row's place is the row's number in the game, places without a row are empty; so the 121 rules of tools/pr_rules.py read
           here what they read in the game. `lead`: the number in the first version of the game (data/pr_concord.json), -1 where there is none
  tables/items, characters, figures, bag, starting_bag     what the format asks for: the bag's items with name, help, price and the row of their own table; who can be in the party; the figures' sheets (tools/module_pictures.py: laid out as Dimensions' own)
  tables/maps, people, talk, exits, chests, events, arrivals     every floor with its name, song and place in the first version, and what stands on it: who walks where and what they say in a new game, what the chests hold (columns every module shares, format.md)
  tables/texts, songs                                      every line of the languages asked for under its key; the songs with the points where they start again
  maps/, tilesets/   every floor on sheets of the squares it uses, each dot doubled (the field walks 32); walls with open and shut sides; water as it looks at rest
  figures/, monsters/, faces/, icons/hand.png, music/      walking figures with their walk, monsters, portraits, the hand, songs as Ogg

Not in it: scenes (the scripts are read, pr_game.py told), what moves on the maps, far and near grounds, effects, the look of the menus."""


def column(name): return re.sub(r'[^a-z0-9_]', '_', name.lower())          # a few names in the game have a capital
def numbered(T): return {r.get('id', i): r for i, r in enumerate(T.rows)}          # one table of FF6 has rows without a number
def whole_number(v): return int(v) if isinstance(v, (int, float)) or isinstance(v, str) and re.match(r'-?\d+$', v) else 0
def colour(row, x): return row[4 * x:4 * x + 4]


def whole(rows): return [r.ljust(64, b'\0') for r in rows] + [bytes(64)] * (16 - len(rows))          # some squares lie on the edge of a sheet that is no multiple of 16


def laid(under, over):
    """A square over another one."""
    out = []
    for a, b in zip(whole(under), whole(over)):
        r = bytearray(a)
        for i in range(0, 64, 4):
            k = b[i + 3]; w = r[i + 3] * (255 - k) // 255; t = k + w
            if k: r[i:i + 4] = bytes(((b[i + j] * k + r[i + j] * w) // t for j in range(3))) + bytes((t,))
        out.append(bytes(r))
    return out


def doubled(rows): return [r for row in rows for r in (b''.join(row[i:i + 4] * 2 for i in range(0, len(row), 4)),) * 2]


def own_dots(picture, side=16):
    """A picture of the interface at the size it was drawn in: the game keeps the old hand of 16 x 16 dots enlarged (every dot 5 x 5) and packed, which leaves noise at the edges of dots, so
    each dot takes the colour most of its square has. None when it is no enlarged picture of that size."""
    k = picture.width // side
    if k < 1 or (picture.width, picture.height) != (k * side, k * side): return None
    out = []; clean = 0
    for y in range(side):
        line = b''
        for x in range(side):
            most, n = collections.Counter(bytes(colour(picture.rows[k * y + j], k * x + i)) for j in range(k) for i in range(k)).most_common(1)[0]
            clean += n; line += most if most[3] else bytes(4)
        out.append(line)
    return pr_media.Picture(out) if clean >= .9 * picture.width * picture.height else None


def strides(acts, name, second):
    """The frames of a walk, each once: the one that stands, a step, with ``second`` the step with the other foot; and whether each is mirrored."""
    act = acts[name]; f = act['frames']; stands = f[-1]; steps = [next((x for x in f if x['sprite_name'] != stands['sprite_name']), f[0])]
    if second: steps.append(next((x for x in acts[name + '-S']['frames'] if x['sprite_name'] != stands['sprite_name']), steps[0]))
    return [(x, bool(x['flip']) != bool(act['is_reverse'])) for x in (stands, *steps)]


def walks_told(builder):
    """How the walks of all figures are told: [figures, right from the pictures of left, of these one mirrored, with a second act, of these sharing just the last pose]."""
    builder.walkers(); n = [0] * 5
    for _p, a in builder.every.values():
        names = {k: [f['sprite_name'] for f in x['frames']] for k, x in a.items()}; same = names['WalkL'] == names['WalkR']; second = all(k + '-S' in a for k in FACINGS)
        for i, yes in enumerate((True, same, same and a['WalkL']['is_reverse'] != a['WalkR']['is_reverse'], second, second and all(set(names[k]) & set(names[k + '-S']) == {names[k][-1]} for k in FACINGS))): n[i] += yes
    return n


#: commands of a script that change nothing one sees of the way itself: sounds, songs, fades, flags, the places Teleport knows
ASIDE = {'Nop', 'RemoveTelepoCache', 'AddTelepoCache', 'PlaySE', 'StopSE', 'PlayEnvSe', 'StopEnvSe', 'PlayBGM', 'StopBGM', 'FadeOut', 'FadeIn', 'ColorFade', 'Wait', 'SetFlag', 'ResetFlag'}


def leads(g, script):
    """(map, point, whether the places before are forgotten) when a script, run with no flag set, does nothing but lead to another map; else None."""
    if not hasattr(g, '_ways_by_script'): g._ways_by_script = {}, {os.path.basename(p)[:-5].lower(): p for p in g.scripts()}
    known, paths = g._ways_by_script
    if script in known: return known[script]
    known[script] = None; path = paths.get((g.rows('script').get(script, {}).get('script_name') or '').lower()); at = steps = forgets = 0
    if not path: return None
    try: commands = g.script(path).commands
    except pr_game.NoScript: return None
    while at < len(commands) and steps < 1000:
        c = commands[at]; steps += 1; at += 1
        if c.name == 'Branch':                                                # a flag or variable, 0 in a new game, beside a number or another one
            v = c.whole[1] if len(c.words) < 3 or c.words[2] in ('', 'imm') else 0; how = {'\uff1d': v == 0, '=': v == 0, '\u2260': v != 0}.get(c.words[1])
            if how is None: return None
            if how: at = c.whole[2]
        elif c.name == 'Jump': at = c.whole[0]
        elif c.name == 'ChangeMap': known[script] = None if c.words and c.words[0] else (c.whole[0], c.whole[1], forgets); break      # with a script to go on with: a scene (III: the airship over the edge of the continent)
        elif c.name not in ASIDE: break
        elif c.name == 'RemoveTelepoCache': forgets = 1
    return known[script]


#: a script goes on over these no further: what comes after is a scene, a fight, or the answer of the player
SCENES = ('ChangeMap', 'ChangeScript', 'SetEntities', 'Encount', 'EncountBoss', 'Select', 'Exit')


def told(g, script):
    """[(key, {place in the text: its words})] of what a script says when it is asked in a new game (no flag set, no answer given), up to the first thing that makes a scene of it."""
    leads(g, script); path = g._ways_by_script[1].get((g.rows('script').get(script, {}).get('script_name') or '').lower()); out = []; flags = {}; back = []; tags = {}; at = steps = 0
    if not path: return out
    try: commands = g.script(path).commands
    except pr_game.NoScript: return out
    while at < len(commands) and steps < 1000:
        c = commands[at]; steps += 1; at += 1
        if c.name == 'Branch':
            v = c.whole[1] if len(c.words) < 3 or c.words[2] in ('', 'imm') else 0; v0 = flags.get((c.words[0], c.whole[0]), 0); how = {'\uff1d': v == v0, '=': v == v0, '\u2260': v != v0}.get(c.words[1])
            if how is None: break
            if how: at = c.whole[2]
        elif c.name.startswith('Branch') or c.name in SCENES: break
        elif c.name == 'Jump': at = c.whole[0]
        elif c.name == 'Call': back.append(at); at = c.whole[0]
        elif c.name == 'Return':
            if not back: break
            at = back.pop()
        elif c.name in ('SetFlag', 'ResetFlag'): flags[c.words[0], c.whole[0]] = int(c.name == 'SetFlag')
        elif c.name == 'Tag': tags[c.words[0].strip('()')] = c.words[1]
        elif c.name in ('Msg', 'MsgFunfare') and c.words and c.words[0]: out.append((c.words[0], dict(tags)))
    return out


class Builder:
    def __init__(self, folder, languages=('en',)):
        self.opened = {}; self.unsaid = collections.Counter()
        self.cut = {}; self.g = pr_game.Game(folder); self.n = self.g.number; self.id = 'ff%d-pixel' % self.n; self.languages = languages; self.edition = 'pixel-remaster-' + ('steam' if self.g.platform.lower().startswith(('steam', 'windows')) else 'android')
        self.pairs = {k: {b: a for a, b in pr_concord.pairs(self.n, k).items()} if k in pr_concord.book()['games'][str(self.n)] else {} for k in ('monsters', 'items', 'spells', 'characters', 'shops', 'fights', 'songs')}; self.old = pr_concord.pairs(self.n, 'maps')

    # ---- tables
    def table(self, name, rows, where, kinds=()):
        kinds = dict(kinds)
        for k in rows[0] if rows else ():
            if k in kinds: continue
            v = [r[k] for r in rows]; kinds[k] = 'text' if any(isinstance(x, str) for x in v) else 'list:' + kind([x for one in v for x in one]) if isinstance(v[0], list) else kind([x or 0 for x in v])
        for r in rows:
            for k, w in kinds.items():
                if r.get(k) is None and not w.startswith('ref'): r[k] = '' if w == 'text' else 0
        return {'table': name, 'source': {'game': 'ff%d' % self.n, 'edition': self.edition, 'from': where}, 'columns': kinds, 'rows': rows}

    def words(self, key, lang='en'): return re.sub(r'\s+', ' ', pr_game.plain(self.g.text(key, lang)).replace('\\n', ' ')).strip()

    def name(self, table, i): return re.sub(r'\s+', ' ', pr_game.plain(self.g.title(table, i)).split('>')[-1]).strip()

    @functools.cached_property
    def signs(self):
        """{the sign of a name in the texts: the name}: the game's own list, in III the four in their order."""
        out = {r['tag_name']: self.words(r['mes_id_name'], self.languages[0]) for r in self.g.table('character_default_name').rows}; out.update(FULL_SPACE=' ', HALF_SPACE=' ', HALF_COLON=':')
        return {**{'PC%d' % (i + 1): c[1] for i, c in enumerate(self.characters()[:4])}, **out}

    def pages(self, key, tags=()):
        """[(who speaks, a page of what is said)] of a line of the game, its signs resolved: names, and what a script puts in; signs of waiting, colour and place are left out, one that a script fills in is three dots, and lines are broken where the window ends."""
        g, lang = self.g, self.languages[0]; signs = {**self.signs, **{k: self.words(v, lang) for k, v in dict(tags).items()}}; glue = '' if lang in ('ja', 'zht', 'zhc', 'th') else ' '
        def clean(t):
            t = re.sub(r'\(([A-Z][A-Z_0-9]+)\)', lambda m: signs.get(m[1], m[0]), pr_game.plain(t)); t = re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', '', t.replace('\\n', glue).replace('\n', glue))).strip()
            self.unsaid.update(re.findall(r'\([A-Z][A-Z_0-9]+\)', t)); return re.sub(r'\([A-Z][A-Z_0-9]+\)', '...', t)
        who = clean(g.lines(lang).speaker(key)); return [(who, t) for t in map(clean, re.split(r'<P>|<AUTO_P>', g.text(key, lang) or '')) if t]

    LEADS = {'monster': 'monsters', 'content': 'items', 'ability': 'spells', 'product_group': 'shops', 'monster_party': 'fights', 'bgm_asset': 'songs', 'character_status': 'characters'}

    def raw(self):
        """Every table of the game: the row's number is its place."""
        out = {}
        for t in sorted(self.g.tables):
            T = self.g.table(t); by = numbered(T); empty = {c: None for c in T.columns}; rows = [{column(c): v for c, v in by.get(i, empty).items()} for i in range(max(by, default=-1) + 1)]
            if t in self.LEADS:
                lead = self.pairs[self.LEADS[t]]
                for i, r in enumerate(rows): r['lead'] = lead.get(i, -1)
            out[t] = self.table(t, rows, 'the table %s of the game, column for column' % t, {column(c): 'u8' for c in T.columns} if not rows else ())
        return out

    @functools.cached_property
    def people(self): import pr_calc; return pr_calc.Calc(self.g).people

    def characters(self):
        """[(row of character_status, name, figure's asset, job)] of those who can be in the party."""
        G = self.g; field = {r['id']: (r['asset_name'] or '').lower() for r in G.table('field_character_asset').rows}; looks = {}; out = []
        for r in G.table('character_asset').rows:                             # by character and job: character_id of field_character_asset is a number of its own
            a, fights = field.get(r['field_character_asset_id']), re.match(r'bc_(ff\d_[a-z]\d+)', (r['asset_name'] or '').lower()); own = 'mo_%s_c00' % fights.group(1) if fights else ''
            if a and fights and fights.group(1) not in a and G.under(RES + 'Chara/Map/' + own + '/', '/anim_info.json'): a = own      # Golbez: his row names a ship, and he has a figure of his own
            if a: looks.setdefault((r['character_id'], r['job_id']), a)
        for i, name in self.people.items():
            if not name.strip('?'): continue                                  # a place without a name of its own
            r = G.rows('character_status')[i]; out.append((i, name, looks.get((i, r.get('job_id', 0)), ''), r.get('job_id', 0)))
        return out

    def tables(self):
        g = self.g; T = self.raw(); own = {1: 'item', 2: 'weapon', 3: 'armor', 4: 'ability'}; spell = {r['type_value']: i for i, r in g.rows('content').items() if r['type_id'] == 4}; last = max(g.rows('content')); items = []; taken = set()
        for i in range(last + 1):
            r = g.rows('content').get(i) or {}; t = own.get(r.get('type_id')); x = g.rows(t).get(r['type_value'], {}) if t else {}; bagged = t in ('item', 'weapon', 'armor')
            items.append({'name': self.name('content', i) if bagged else '', 'help': self.words(r.get('mes_id_description')) if bagged else '', 'kind': r.get('type_id', 0), 'row': r.get('type_value', 0), 'buy': x.get('buy') or 0, 'sell': x.get('sell') or 0, 'lead': self.pairs['items'].get(i, -1)})
        for t, of in (('ability', 'mes_id_description'), ('command', None), ('job', None)):      # names in words, for the menu
            T[t]['columns'].update(name='text', **({'help': 'text'} if of else {}))
            for i, x in enumerate(T[t]['rows']): has = i in g.rows(t); x['name'] = self.name(t, i) if has else ''; x.update({'help': self.words(g.rows('content').get(spell.get(i), {}).get(of))} if of else {})
        T['items'] = self.table('items', items, "the table content, by which bag, chests and shops count: name and help in words; kind: 1 an item, 2 a weapon, 3 a piece of armour, 4 a spell (no name here: not in the bag), 5 gil; row: its row in item, weapon, armor or ability")
        T['bag'] = self.table('bag', [{'table': 'items', 'first': 0, 'many': len(items), 'most': 99}], 'every row of items has a place by its own number, 99 of one (from play)', {'table': 'text', 'first': 'u16', 'many': 'u16', 'most': 'u8'})
        T['starting_bag'] = self.table('starting_bag', [], "a new game's bag is not read: no row is written, which does not say that the bag is empty", {'slot': 'u16', 'number': 'u16', 'count': 'u8'})
        self.figure_names = sorted(self.walkers(), key=lambda a: (a not in [c[2] for c in self.characters()], a)); at = {a: i for i, a in enumerate(self.figure_names)}
        T['figures'] = self.table('figures', [{'name': self.file(a), 'walk': module_pictures.WALK, 'ticks': module_pictures.TICKS} for a in self.figure_names], 'the figures of the field (Res/Chara/Map: WalkB, Default, WalkL and their -S of anim_info.json) and in battle (Res/Chara/Battle, paired by character_asset), each a sheet as Dimensions lays its own out (tools/module_pictures.py), each dot doubled', {'name': 'text', 'walk': 'list:u8', 'ticks': 'u8'})
        who = []
        for i, name, asset, job in self.characters(): who.append({'name': name, 'face': slug(name, i, taken) + '.png' if self.face(asset) else '', 'figure': at.get(asset), 'status': i, 'job_row': job, 'job': job if self.name('job', job) else None, 'lead': self.pairs['characters'].get(i, -1)})
        T['characters'] = self.table('characters', who, 'who can be in the party: rows of character_status, one of each; status: its row there, job_row and job: its row in job', {'figure': 'ref:figures', 'job': 'ref:job'})
        floors = [(p, f) for p in g.maps for f in g.floors(p)]; row = {r['map_name']: r for r in reversed(g.table('map').rows)}; taken = set(); maps = []; self.files = {}
        for p, f in floors:
            r = row.get(f, {}); name = self.name('map', r['id']) if r else ''; old = self.old.get(f); self.files[f] = f.lower(); F = g.floor(p, f)
            name = '' if re.match(r'map_\d', name, re.I) else name; area = self.name('area', r['area_id']) if r.get('area_id') else ''      # a floor without words of its own bears the name of its file
            maps.append({'name': name, 'title': name if name.startswith(area) else (area + ' ' + name).strip(), 'map': self.files[f], 'package': p, 'number': r.get('id', 0), 'song': r.get('bgm_id', 0), 'width': F.width, 'height': F.height, 'lead': old[0] if old else -1, 'lead_right': old[1] if old else 0, 'lead_down': old[2] if old else 0})
        T['maps'] = self.table('maps', maps, "every floor; map: its file in maps/; number: its row in the table map, 0 without one; song: a row of bgm_asset; name: what the floor is called, title: with the place it belongs to (the table area); lead: the map of the first version, whose square (x, y) is (x + lead_right, y + lead_down) here", {'name': 'text', 'title': 'text', 'lead': 'i16', 'lead_right': 'i16', 'lead_down': 'i16'})
        place = {f: i for i, (_p, f) in enumerate(floors)}; numbered = {r['id']: place[f] for f, r in row.items() if f in place}; P, X, C, E, A = [], [], [], [], []; talk = {}; asset = {r['id']: (r.get('asset_name') or '').lower() for r in g.table('mapobject').rows}
        for m, (p, f) in enumerate(floors):
            around = [(o.values['object_type'], o.source, o.values.get('object_id'), int(o.x // 16), int(o.y // 16), max(1, int(o.width // 16)), max(1, int(o.height // 16))) for o in g.floor(p, f).objects if o.values.get('object_type') in (AREA, RELAY)]
            for o in g.floor(p, f).objects:
                v = o.values; k = v.get('object_type'); one = {'map': m, 'x': int(o.x // 16), 'y': int(o.y // 16), 'level': next((i for i, q in enumerate(LEVELS) if o.layer.startswith(q)), 1), 'scene': (o.source or '')}; size = {'wide': max(1, int(o.width + 15) // 16), 'high': max(1, int(o.height + 15) // 16)}; num = lambda key: whole_number(v.get(key))
                if k in PEOPLE: 
                    area = next((a[3:] for a in around if a[0] == AREA and a[1] == o.source and a[2] == num('link_object_id')), None) if num('move_type') == 2 else None; over = [i for a in around if a[0] == RELAY and a[1] in ('', o.source)
                            for dx, dy in module_people.STEPS for i in range(1, min(module_people.FAR, a[6] if dy else a[5]) + 1) if a[3] <= one['x'] - dx * i < a[3] + a[5] and a[4] <= one['y'] - dy * i < a[4] + a[6]]
                    lines = [q for key, tags in (told(g, num('script_id')) if num('script_id') else ()) for q in self.pages(key, tags)] or (self.pages(v['message_key']) if v.get('message_key') else [])
                    P.append({**one, 'figure': at.get(asset.get(num('asset_id'), '')), 'says': [talk.setdefault(q, len(talk)) for q in lines], 'facing': FACING.get(num('direction'), 1), 'solid': int(v.get('collision') is not False), 'turns': int(v.get('turn_around') is not False and asset.get(num('asset_id')) not in self.still),
                              'moves': int(bool(area)), 'treads': int(bool(v.get('idling'))), 'pause': PAUSES.get(num('move_interval_id'), 95), 'pace': PACES.get(num('move_speed_id'), 6), **dict(zip(('area_x', 'area_y', 'area_wide', 'area_high'), area or (0,) * 4)), 'over': max(over, default=0),
                              'there': int(not o.source), 'picture': asset.get(num('asset_id'), ''), 'script': num('script_id'), 'shop': num('product_group_id') if k == 17 else 0, 'way': num('move_type')})
                elif k == WAYS: X.append({**one, **size, 'to_map': numbered.get(num('map_id'), -1), 'to_number': num('map_id'), 'to_point': num('point_id')})
                elif k == CHEST: 
                    gil = items[num('content_id')]['kind'] == 5; C.append({**one, 'mark': num('flag_id'), 'number': -1 if gil else num('content_id') or -1, 'count': 1 if gil else max(1, num('content_num')), 'gil': num('content_num') if gil else 0, 'solid': int(v.get('collision') is not False),
                                                                          'closed': 0, 'opened': 0, 'there': int(not o.source), 'script': num('script_id')})
                elif k in EVENTS: E.append({**one, **size, 'kind': k, 'script': num('script_id')})
                elif k == POINT: A.append({**one, 'number': num('object_id'), 'facing': num('direction')})
        for e in E:                                                          # towns of V and VI are left by a script that asks which world it is
            to = leads(g, e['script']) if e['kind'] == 2 and not e['scene'] else None
            if to: X.append({**{k: v for k, v in e.items() if k not in ('kind', 'script')}, 'to_map': numbered.get(to[0], -1), 'to_number': to[0], 'to_point': to[1], 'script': e['script'], 'forgets': to[2]})
        come = {}
        for a in A: come.setdefault((a['map'], a['number']), a)
        for x in X:
            a = come.get((x['to_map'], x['to_point'])); x.update(to_x=a['x'] if a else 0, to_y=a['y'] if a else 0, way=2 * x.pop('forgets', 0), script=x.get('script', 0), facing_to={1: 0, 2: 3, 4: 1, 8: 2}.get(a['facing'], 4) if a else 4, there=int(not x['scene'] and bool(a)))
        about = "; level: the layer it is on (0 Bottom, 1 Ground, 2 Upper); scene: the part of the story's entity file that brings it, empty for what is always there"; ref = {'map': 'ref:maps', 'scene': 'text'}
        T['talk'] = self.table('talk', [{'speaker': a, 'text': b} for a, b in talk], 'what people say, a page a row: the line that a person names, or what the script they name says in a new game, up to its first choice, fight or scene; names put in for their signs', module_people.TALK_COLUMNS)
        T['people'] = self.table('people', P, 'NPC and ShopNPC of each floor in the common columns (format.md, "People and chests"); picture: its asset; script: a row of the table script; shop: a row of product_group; way: how the game moves them (1 on the spot, 2 about in an area, 3 along a line, which is not walked here)' + about, {**ref, **module_people.PEOPLE_COLUMNS, 'picture': 'text'})
        T['exits'] = self.table('exits', X, 'GotoMap of each floor: where it lies and its size; behind them the events whose script, with no flag set, does nothing but lead to another map (script: a row of the table script, else 0); to_map: a row of maps (-1: not a floor of its own), to_point: the arrival there, a row of arrivals, whose square and direction (1 north, 2 east, 4 south, 8 west) stand here as to_x, to_y, facing_to; there: 0 for those a part of the story brings; ' + module_ways.SAYS + about, {**ref, 'to_map': 'i32'})
        T['chests'] = self.table('chests', C, 'TreasureBox of each floor in the common columns (format.md, "People and chests"); mark: its flag, by which the game remembers it; opened: the last picture of its squares; script: a row of the table script, most of them a fight before one gets it, which is not fought here' + about, {**ref, **module_people.CHEST_COLUMNS})
        T['events'] = self.table('events', E, 'what starts a script by itself: 2 an event, 8 a thing that opens, 9 a save point, 28 chance, 30 a switch' + about, ref)
        T['arrivals'] = self.table('arrivals', A, 'PointIn of each floor: number is what to_point of an exit names' + about, ref)
        keys = sorted({k for l in self.languages for k in g.lines(l)}); T['texts'] = self.table('texts', [{'key': k, **{l: g.text(k, l) for l in self.languages}} for k in keys], 'every line under the key that scripts and tables name, with the signs of the game in it', {'key': 'text', **{l: 'text' for l in self.languages}})
        self.widen(T); return T

    def widen(self, T):
        """The columns that a provider of these rules reads have the kinds that it reads them in, whatever this edition's numbers would fit into."""
        import module_check
        for slot in module_check.providers()['slots'].values():
            for name, about in slot.get('providers', {}).items() if slot.get('kind') == 'provider' else ():
                for t, columns in about.get('columns', {}).items() if name in RULES[self.n] else (): T[t]['columns'].update(columns)

    # ---- pictures
    def file(self, asset): return asset.replace(' ', '-')

    def shown(self, folder):
        """{small name: picture} of the sprites of a figure."""
        p = self.g.under(RES + folder + '/', '.png'); return {k.lower(): v for k, v in pr_media.sprites(self.g.home(p[0])).items()} if p else {}

    @functools.cached_property
    def standing(self):
        """The assets of everybody who stands on a floor."""
        g = self.g; have = {o.values.get('asset_id') for p in g.maps for f in g.floors(p) for o in g.floor(p, f).objects if o.values.get('object_type') in PEOPLE}; return {(r.get('asset_name') or '').lower() for r in g.table('mapobject').rows if r['id'] in have}

    @functools.lru_cache(None)
    def walkers(self):
        """The assets that can walk to all four sides, and of those that stand on a floor the ones with a single way (a keeper, a crystal: ``still``, the same picture whichever way they look); ``walks``: {asset: (path, acts)}. ``large``: those whose walk does not fit a cell of 48 x 48 (most of FF6: 25 or 26 dots tall); they have the double sheet."""
        self.walks = {}; self.large = set(); self.still = {}
        for p in self.g.under(RES + 'Chara/Map/', '/anim_info.json'):
            asset = p.split('/')[-2].lower(); a = {x['name']: x for x in self.g.data(p)['animation']}
            if not self.shown('Chara/Map/' + p.split('/')[-2]): continue
            if set(FACINGS) <= set(a) and all(len(a[k]['frames']) > 1 for k in FACINGS): self.walks[asset] = p, a
            elif 'Default' in a and asset in self.standing: self.still[asset] = p, {k: a['Default'] for k in FACINGS}
        self.every = dict(self.walks); self.walks.update(self.still); self.unseen = [k for k in self.walks if any(module_pictures.empty(q) for way, q in self.walk(k)[0].items() if way in ('up', 'down', 'left'))]          # an asset with a way that shows nothing: no figure
        for asset in self.unseen: del self.walks[asset]
        self.large = {k for k in self.walks if self.walk(k)[1]}
        for asset in [k for k in self.large if self.walk(k)[1]]: del self.walks[asset]          # larger than 96 dots: none so far
        return tuple(self.walks)

    @functools.cached_property
    def fighters(self):
        """{a figure of the field: [the figures in battle that go with it, its own first]} by the game's own table character_asset; a member in a job has one a job."""
        field = {r['id']: r['asset_name'].lower() for r in self.g.table('field_character_asset').rows if r['asset_name']}; out = {}; start = {(i, job) for i, _name, _asset, job in self.characters()}
        there = {p.split('/')[-2].lower() for p in self.g.under(RES + 'Chara/Battle/', '.png')}
        for r in sorted(self.g.table('character_asset').rows, key=lambda r: ((r['character_id'], r['job_id']) not in start, r['id'])):
            name = (r['asset_name'] or '').lower(); name = name if name in there else re.sub(r'_c\d+$', '', name)
            if name in there and name not in out.setdefault(field.get(r['field_character_asset_id'], ''), []): out[field.get(r['field_character_asset_id'], '')].append(name)
        return out

    def cell(self, picture, times, mirrored=False, right=0, up=0):
        """(a sprite, every dot doubled, as a cell of a character's sheet; dots that reach out of it). It stands on the lower edge of its picture, moved by its offsets."""
        rows = doubled(picture.rows); w, h = 2 * picture.width, 2 * picture.height; one = w, h, b''.join(rows); one = module_pictures.mirrored(one) if mirrored else one
        if right or up: g = 2 * max(abs(right), abs(up)); wide = bytearray(4 * (w + 2 * g) * (h + g)); W = w + 2 * g; [wide.__setitem__(slice(4 * ((g - 2 * up + y) * W + g + 2 * right), 4 * ((g - 2 * up + y) * W + g + 2 * right + w)), one[2][4 * y * w:4 * (y + 1) * w]) for y in range(h) if g - 2 * up + y < h + g]; one = W, h + g, bytes(wide)
        return module_pictures.fitted(one, times)

    def walk(self, asset):
        """({cell: picture}, dots that reach out) of the walks up, down and to the left (to the right is the same mirrored: is_reverse). An act ends in the pose that stands; FF6 has the step
        with the other foot as an act of its own (``-S``), the others only one step a way."""
        p, a = self.walks[asset]; times = 1 + (asset in self.large); have = self.shown('Chara/Map/' + p.split('/')[-2]); second = all(k + '-S' in a for k in FACINGS); poses = {}; lost = 0
        for way, k in (('up', 'WalkB'), ('down', 'Default'), ('left', 'WalkL')):
            for name, (f, mirrored) in zip((way, way + ' step', way + ' other step'), strides(a, k, second)): poses[name], out = self.cell(have[f['sprite_name'].lower()], times, mirrored, round(f['offsetx']), round(f['offsety'])); lost += out
        return poses, lost

    def character(self, asset, fighter=None):
        """The sheet of a figure (module_pictures.py): its walk and, for who fights, the poses of ``fighter`` in battle (Res/Chara/Battle), which bear the makers' own names. What Dimensions has no
        cell for comes below; a pose that is another one mirrored is left out."""
        poses, _lost = self.walk(asset); times = 1 + (asset in self.large); field = self.shown('Chara/Map/' + self.walks[asset][0].split('/')[-2]); fight = next((self.shown('Chara/Battle/' + d) for d in {p.split('/')[-2] for p in self.g.under(RES + 'Chara/Battle/', '.png')} if d.lower() == fighter), {}) if fighter else {}; used = set()
        for have, cells in ((field, FIELD), (fight, FIGHTS)):
            for cell, names in cells.items():
                name = next((n for n in names if n in have and any(have[n].rows[y][x] for y in range(have[n].height) for x in range(3, 4 * have[n].width, 4))), None)
                if name: poses[cell], lost = self.cell(have[name], times); used.add(name); self.cut[asset, name] = lost
        rest = {**field, **fight}; more = [rest[n] for n in sorted(rest) if n not in used and not re.match(r'(walk|default|tent|wind)', n) and not (n.replace('r_', '_') in rest and 'r_' in n)] if fight else []
        return module_pictures.sheet(poses, [self.cell(q, times)[0] for q in more[:20]], battle=bool(fight), times=times)

    def face(self, asset):
        q = re.search(r'_p(\d+)(_c\d+)?$', asset); name = 'FA_FF%d_P%s' % (self.n, q.group(1)) if q else ''
        return next((f for f in (name + (q.group(2) or '').upper(), name + '_C00', name) if self.g.under(RES + 'Chara/Face/' + f + '/', '.png')), None) if q else None

    # ---- maps
    def level(self, F):
        """The layer people walk on: where most of them stand, arrive or live."""
        c = collections.Counter(next((q for q in LEVELS if o.layer.startswith(q)), 'Ground') for o in F.objects if o.values.get('object_type') in STANDS); have = [q for q in LEVELS if any(k.startswith(q) for k in F.collision)] or list(LEVELS); return max(have, key=lambda q: (c[q], q == 'Ground'))

    @functools.cached_property
    def afoot(self):
        """Kinds of ground of a world that one may walk on: the first row of transportation_group is going on foot."""
        r = self.g.rows('transportation_group').get(1, {}); return {int(re.sub(r'\D', '', k)) for k, v in r.items() if k.startswith('type') and v}

    def walls(self, F, level):
        W, H = F.width, F.height; c = next((v for k, v in F.collision.items() if k.startswith(level)), None)
        if c is None and F.attribute: a = next(iter(F.attribute.values())); return [''.join('.' if a[y * W + x] in self.afoot else '#' for x in range(W)) for y in range(H)]
        return [''.join(SIDES.get(c[y * W + x], '#') for x in range(W)) for y in range(H)] if c else ['.' * W] * H

    def calm(self, live, layer, square, mask, n, c):
        """A square under water at rest: the ground as the picture program tones it, with the mean colour of its pattern (or its own colour) laid over by depth; no noise and no light."""
        rows, wet = live.S.square(square), live.S.square(mask); own = n['_UseCustomWaterColor']; tint = [pr_moving.mix((p,), (q,), own)[0] for p, q in zip(self.pattern(live), c['_WaterColor'])]; out = []; end = c['_WaterColor'][3] if '_WaterOffsetX' in n else 1
        for r, w in zip(rows, wet):
            b = bytearray(r)
            for x in range(16):
                m = colour(w, x)
                if r[4 * x + 3] < 254 or not m[3] or m[0]: continue
                p = [v / 255 for v in r[4 * x:4 * x + 3]]; grey = sum(p) / 3; p = [(grey + (v - grey) * n.get('_BaseColorSaturation', 1.0)) * n.get('_BaseColorBrightness', 1.0) for v in p]; k = m[3] / 255 * n['_WaterBlendRatio']; p = [v + (t - v) * k for v, t in zip(p, tint)]
                b[4 * x:4 * x + 3] = bytes(min(255, max(0, round(o + (255 * v - o) * end))) for o, v in zip(r[4 * x:4 * x + 3], p))
            out.append(bytes(b))
        return out

    def pattern(self, live):
        if not hasattr(self, '_pattern'): r = live.look(pr_moving.COMMON % pr_moving.PICTURES['_CondensingPatternTex']).rows; b = b''.join(r); self._pattern = [sum(b[i::4]) / (len(b) // 4) / 255 for i in range(3)]
        return self._pattern

    def map_built(self, package, floor, tilesets=None):
        """A floor as the format writes it, its sheets put into ``tilesets``. Tile 0 stays empty; what lies behind everything is a layer of its own where it is not black."""
        live = pr_moving.Moving(self.g, package, floor); F = live.F; W, H = F.width, F.height; level = self.level(F); number, pictures, alike = {}, [None], {(bytes(64),) * 16: 0}; layers = []
        def tile(key, make):
            """The number of a square on the floor's sheets; two that show the same are one, one that shows nothing is 0."""
            if key not in number:
                rows = tuple(whole(make()))
                if rows not in alike: alike[rows] = len(pictures); pictures.append(rows)
                number[key] = alike[rows]
            return number[key]
        back = live.back
        if live.seas: _n, c, _t = next(iter(live.seas.values())); back = tuple(min(1.0, a + .5 * b) for a, b in zip(c['_OceanBaseColor'], c['_OceanAddColor']))          # the sea's own colour under half a wave
        if any(back[:3]): one = tile('back', lambda: [pr_moving.bytes4((*back[:3], 1.0)) * 16] * 16); layers.append((True, [[one] * W for _ in range(H)]))
        over_ = False; under = []
        for q in LEVELS + ('Ceil',):
            l = next((l for l in live.layers if l.name == 'TileGroup/%sLayer' % q), None)
            if l and any(l.squares):
                water = live.water.get(l.name); rows = []
                for y in range(H):
                    line = []
                    for x in range(W):
                        s = l.squares[y * W + x]; m = water[0][y * W + x] if water else 0
                        if s and live.regions.get((None, x, y), live.regions.get((l.name.split('/')[1], x, y))): s = live.of(s, 0, (x, y), l.name.split('/')[1])          # waits in its last picture
                        line.append(0 if not s else tile((s, l.opacity), lambda s=s, o=l.opacity: self.thin(live.S.square(s), o)) if not m else tile((s, m, l.name), lambda s=s, m=m, w=water, l=l: self.calm(live, l.name, s, m, w[1], w[2])))
                    rows.append(line)
                if not over_: under.append((len(layers), l))
                layers.append((not over_, rows))
            if q == level: over_ = True
        for o in F.objects:                                                  # a chest opened: everything under the figures there, with the last picture of the squares that wait for it
            x, y = int(o.x // 16), int(o.y // 16)
            if o.values.get('object_type') != CHEST or not (0 <= x < W and 0 <= y < H): continue
            last = {}
            for k, l in under:
                s = l.squares[y * W + x]; show = live.shows.get(s & 0x1FFFFFFF)
                if show and (show[0][0] <= 10 or (None, x, y) in live.regions or (l.name.split('/')[1], x, y) in live.regions): last[k] = self.thin(live.S.square(s & ~0x1FFFFFFF | show[-1][1]), l.opacity)
            if last: self.opened[floor, x, y] = tile(('opened', x, y), lambda: functools.reduce(laid, [last.get(k) or pictures[rows[y][x]] or [bytes(64)] * 16 for k, (_u, rows) in enumerate(layers) if _u]))
        layers = layers or [(True, [[0] * W for _ in range(H)])]; layers[0] = (True, layers[0][1]); name = floor.lower(); sheets = []
        for k in range((len(pictures) + 255) // 256):
            sheets.append('%s-%d' % (name, k + 1))
            if tilesets:
                mine = pictures[256 * k:256 * k + 256]; rows = []
                for r in range(0, len(mine), 16):
                    cut = [doubled(p) if p else [bytes(128)] * 32 for p in mine[r:r + 16]]; rows += [b''.join(c[y] for c in cut) + bytes(128 * (16 - len(cut))) for y in range(32)]
                with open(os.path.join(tilesets, sheets[-1] + '.png'), 'wb') as f: f.write(pr_media.Picture(rows).png())
        walls = self.walls(F, level)
        if not any(s != '#' for line in walls for s in line): walls = ['.' * W] * H
        free = lambda x, y: 0 <= x < W and 0 <= y < H and walls[y][x] not in '#0'
        at = next(((int(o.x // 16), int(o.y // 16)) for o in F.objects if o.values.get('object_type') == POINT and free(int(o.x // 16), int(o.y // 16))), None) or min((abs(x - W // 2) + abs(y - H // 2), x, y) for y in range(H) for x in range(W) if free(x, y))[1:]
        return {'map': name, 'size': [W, H], 'dots': 32, 'sheets': sheets, 'layers': [{'under': u, 'tiles': t} for u, t in layers], 'walls': walls, 'start': {'x': at[0], 'y': at[1], 'facing': 'down'}}

    @staticmethod
    def thin(rows, opacity): return rows if opacity == 1 else [bytes(v if i % 4 < 3 else round(v * opacity) for i, v in enumerate(r)) for r in rows]

    # ---- the module
    def manifest(self, tables, start):
        time, growth, magic, gear, battle, ai = RULES[self.n]; a, r, p = PARTY[self.n]
        return {'format': 'module/1', 'id': self.id, 'title': GAMES[self.n] + ' (Pixel Remaster)', 'author': "built by tools/pr_module.py from the owner's own files", 'version': '1', 'saves': 1, 'local': True, 'sources': [{'game': 'ff%d' % self.n, 'edition': self.edition}],
                'ruleset': {'name': 'ff%d' % self.n, 'party': {'active': a, 'reserve': r, 'parties': p}, 'turns': time, 'growth': [growth], 'abilities': [magic], 'resources': ['items'] + (['mp'] if self.n not in (1, 3) else []), 'equipment': gear, 'battle': battle, 'monsters': ai, 'menus': MENUS, 'look': 'ffseraph'},
                'cheats': {'everything': True, 'party': True}, 'tables': {k: 'tables/%s.json' % k for k in tables}, 'start': {'party': [0], **({'map': start} if start else {})}}

    def write(self, out, only=KINDS, songs=None, floors=None):
        import module_check
        made = collections.Counter(); d = lambda *p: os.path.join(out, *p); os.makedirs(out, exist_ok=True); T = self.tables(); g = self.g
        def keep(folder, name, data):
            os.makedirs(d(folder), exist_ok=True); made[folder] += 1
            with open(d(folder, name), 'wb') as f: f.write(data)
        if 'maps' in only:
            os.makedirs(d('maps'), exist_ok=True); os.makedirs(d('tilesets'), exist_ok=True)
            for row in T['maps']['rows']:
                f = next(k for k, v in self.files.items() if v == row['map'])
                if floors and f not in floors: row['map'] = ''; continue
                one = self.map_built(row['package'], f, d('tilesets')); module_check.map_written(row['map'], one, out); keep('maps', row['map'] + '.json', json.dumps(one, separators=(',', ':')).encode()); made['maps'] -= 1; keep('maps', row['map'] + '.map', module_check.map_pack(one))
                made['more than two sheets'] += len(one['sheets']) > 2; made['squares'] += row['width'] * row['height']; made['squares shut'] += sum(l.count('#') for l in one['walls']); made['squares open to some sides'] += sum(s not in '#.' for l in one['walls'] for s in l)
        else:
            for row in T['maps']['rows']: row['map'] = ''
        names = {i: f for i, f in enumerate(f for p in g.maps for f in g.floors(p))}
        for c in T['chests']['rows']: c['opened'] = self.opened.get((names[c['map']], c['x'], c['y']), 0); made['chests that are seen to open'] += c['opened'] > 0
        for a in self.figure_names:                                              # the tables name them, so they are always there
            if 'figures' in only or 'tables' in only:
                fighters = self.fighters.get(a, []); keep('figures', self.file(a) + '.png', module_pictures.png(self.character(a, fighters[0] if fighters else None)))
                if 'figures' in only:
                    for other in fighters[1:]: keep('figures', self.file(other) + '.png', module_pictures.png(self.character(a, other))); made['members in another job'] += 1
        made['figures with one way alone'] = len(self.still.keys() & self.walks.keys()); made['figures with the double sheet'] = len(self.large); made['figures with a way that shows nothing, left out'] = len(self.unseen); made['poses cut at the edge'] = sum(v > 0 for v in self.cut.values()); made['dots lost there'] = sum(self.cut.values()) // 4
        if 'faces' in only or 'tables' in only:
            for row, (_i, _name, asset, _j) in zip(T['characters']['rows'], self.characters()):
                if row['face']: p = self.shown('Chara/Face/' + self.face(asset)); keep('faces', row['face'], (p.get('default_00') or next(iter(p.values()))).png()) if p else row.update(face='')      # beside it lie the toad, the pig and the small one
        if 'icons' in only:
            p = next(iter(g.under('Assets/GameAssets/', '/cursor_finger.png')), None)
            try: hand = {k.lower(): v for k, v in pr_media.sprites(g.home(p)).items()}.get('cursor_finger') if p else None
            except FileNotFoundError: hand = None                                     # a part of a game
            hand = own_dots(hand) if hand else None
            if hand: keep('icons', 'hand.png', hand.png())
        if 'monsters' in only: self.monsters(keep, T)
        self.songs(keep, T, 'music' in only, songs)
        if 'tables' in only:
            os.makedirs(d('tables'), exist_ok=True)
            for name, t in T.items():
                with open(d('tables', name + '.json'), 'w', encoding='utf-8') as f: json.dump(t, f, ensure_ascii=False, indent=0)
            with open(d('README.txt'), 'w', encoding='utf-8') as f: f.write('%s as a game module, built from your own copy of the Pixel Remaster.\nIt is your game: keep it on your machine and give it to nobody.\n' % GAMES[self.n])
            start = START[self.n].lower(); made['tables'] = len(T); made['rows'] = sum(len(t['rows']) for t in T.values())
            with open(d('module.json'), 'w', encoding='utf-8') as f: json.dump(self.manifest(T, start if os.path.isfile(d('maps', start + '.json')) else None), f, ensure_ascii=False, indent=1)
            m, tables = module_check.load(out)
            with open(d('tables.ffmd'), 'wb') as f: f.write(module_check.pack(tables))
            with open(d('ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(module_check.card(m))
            made['bytes of the packed tables'] = os.path.getsize(d('tables.ffmd'))
        return made

    def monsters(self, keep, T):
        """A picture for each asset that a monster wears, named after the first who wears it; the column ``picture`` of the table monster names it."""
        g = self.g; have = {os.path.basename(p)[:-4].lower(): p for p in g.under(RES + 'Battle/Monster/', '.png')}; asset = {r['id']: ('%s_%s' % (r['group_name'], r['asset_name'])).lower() for r in g.table('monster_asset').rows}; named, taken = {}, set(); T['monster']['columns']['picture'] = 'text'
        for i, row in enumerate(T['monster']['rows']):
            a = asset.get(row['monster_asset_id'], ''); row['picture'] = ''
            if a not in have: continue
            if a not in named:
                try: q = {k.lower(): v for k, v in pr_media.sprites(g.home(have[a])).items()}.get(a)
                except (FileNotFoundError, ValueError): q = None
                named[a] = slug(self.name('monster', i), i, taken) + '.png' if q else ''
                if q: keep('monsters', named[a], q.png())
            row['picture'] = named[a]

    def songs(self, keep, T, wanted, most):
        import pr_sound
        g = self.g; called = pr_sound.titles(g); taken = set(); rows = []; library = None; tool = shutil.which('ffmpeg'); paths = {v.lower(): p for p, v in pr_sound.sounds(g).items()}; by = {r['id']: r['asset_name'].split('.')[0].lower() for r in g.table('bgm_asset').rows}; done = 0
        for i in range(max(by, default=-1) + 1):
            file = by.get(i, ''); title = pr_game.plain(called.get(file, '')).strip(); row = {'name': title, 'file': '', 'asset': file, 'loop_start': 0, 'loop_end': 0, 'rate': 0, 'lead': self.pairs['songs'].get(i, -1)}; rows.append(row); p = paths.get(file)
            if not wanted or not p or not tool or most is not None and done >= most: continue
            try: s = pr_sound.Sound(g.raw(p))
            except FileNotFoundError: continue
            if not s.streams: continue
            library = library or pr_sound.Library(g.folder); name = slug(title, i, taken) + '.ogg'
            with tempfile.TemporaryDirectory() as tmp:
                w, o = os.path.join(tmp, 'a.wav'), os.path.join(tmp, 'a.ogg'); pr_sound.wav(w, s, pr_sound.samples(s, library)); subprocess.run([tool, '-v', 'error', '-y', '-i', w, '-c:a', 'libvorbis', '-q:a', '5', o], check=True)
                with open(o, 'rb') as f: keep('music', name, f.read())
            row.update(file=name, rate=s.rate); done += 1
            if s.loop: row.update(loop_start=s.loop[0], loop_end=s.loop[1])
        T['songs'] = self.table('songs', rows, "the table bgm_asset by its own numbers: the title is the one in the game's own sound player; loop: samples between which it goes on; file: empty where the song was not built", {'name': 'text', 'file': 'text', 'asset': 'text'})


def answers(G, folder):
    """Who answers from every free square of a built module's maps to every side, by the common rule (tools/module_people.py) and by the game's own (``FieldPlayerController::GetSearchRange``: one square ahead, and
    through a place of RelayInteraction there, a counter or a grille, as many more as it is deep) [equal, only by the common rule, only by the game's]."""
    town = module_people.Town(folder); names = {f.lower(): (p, f) for p in G.maps for f in G.floors(p)}; out = [0, 0, 0]; town.go = lambda way: None
    for row, one in enumerate(town.maps):
        town.row = row
        if not one['map']: continue
        town.come()
        if not town.here: continue
        land = town.land(row); relays = [(int(o.x // 16), int(o.y // 16), max(1, int(o.width // 16)), max(1, int(o.height // 16))) for o in G.floor(*names[one['map']]).objects if o.values.get('object_type') == RELAY and not o.source]; looks = [p.facing for p in town.here]; town.marks = {c['mark'] for c in town.boxes}
        for y in range(land.h):
            for x in range(land.w):
                if land.blocked(x, y) or any(p.r['solid'] and p.on(x, y) for p in town.here): continue
                for d, (dx, dy) in enumerate(module_people.STEPS):
                    reach = 1 + sum(r[3] if dy else r[2] for r in relays if r[0] <= x + dx < r[0] + r[2] and r[1] <= y + dy < r[1] + r[3])
                    game = next((p.r['row'] for k in range(1, reach + 1) for p in town.here if p.r['says'] and p.on(x + dx * k, y + dy * k)), -1); town.x, town.y, town.facing, town.turned = x, y, d, None; here = town.ask()
                    for p, look in zip(town.here, looks): p.facing = look
                    if (here, game) != (-1, -1): out[0 if here == game else 1 if game < 0 else 2] += 1
    return out


def check(folder, floors=None):
    """Tables, figures and maps (all, or those named) built into a folder of their own and judged. [(what, whether it holds, what was seen)]"""
    import module_check
    with tempfile.TemporaryDirectory() as tmp:
        b = Builder(folder); out = os.path.join(tmp, 'modules', b.id); made = b.write(out, ('tables', 'maps'), floors=floors); _m, tables = module_check.load(out)
        with open(os.path.join(out, 'tables.ffmd'), 'rb') as f: back = module_check.same(tables, module_check.read(f.read()))
        judged = module_pictures.judged(out); G = b.g; same = all(tables[t]['rows'][i][column(c)] in ((v,) if v is not None else ('', 0)) for t in G.tables for i, r in numbered(G.table(t)).items() for c, v in r.items())
        T = {k: t['rows'] for k, t in tables.items()}; walls = {}; seen = collections.Counter()
        for i, r in enumerate(T['maps']):
            if r['map']:
                with open(os.path.join(out, 'maps', r['map'] + '.json'), encoding='utf-8') as f: walls[i] = json.load(f)['walls']
        for kind_ in ('people', 'arrivals', 'chests', 'exits'):
            for r in T[kind_]:
                w = walls.get(r['map'])
                if w and r['y'] < len(w) and r['x'] < len(w[0]): seen[kind_] += 1; seen[kind_ + ' on open squares'] += w[r['y']][r['x']] != '#'
        spoken = answers(G, out) if not floors else [1, 0, 0]
        lead = {k: sum(r['lead'] >= 0 for r in T[k]) for k in ('monster', 'items', 'ability', 'characters', 'maps', 'monster_party', 'product_group', 'bgm_asset')}
    return [('the checker of the format reads the module and finds nothing wrong', True, dict(made)), ('the packed tables read back the same', back is True, made['bytes of the packed tables']), ('every table of the game comes back value for value from the module', same, len(G.tables)),
            ('one arrives on open squares', seen['arrivals on open squares'] >= .92 * seen['arrivals'], dict(seen)), ('rows that name their number in the first version', all(v for k, v in lead.items() if k != 'characters'), lead),
            ('who answers from where: as the game reaches over counters and grilles, but for a few through a wall beside them', spoken[0] > 20 * (spoken[1] + spoken[2]) and spoken[2] < 3, spoken),
            ('the sheets are laid out as Dimensions\' own, and nobody stands in a stride', judged['sheets'] == judged['laid out as Dimensions\''] and judged['feet further apart in the step to the side'] >= .6 * judged['sheets'], judged)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('game', nargs='?'); ap.add_argument('--out'); ap.add_argument('--modules', metavar='DIR'); ap.add_argument('--only', default=','.join(KINDS)); ap.add_argument('--languages', default='en'); ap.add_argument('--songs', type=int)
    for x in ('plan', 'check'): ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.plan: print(PLAN); return 0
    if not a.game: ap.error('a folder of a Pixel Remaster is needed')
    if a.check:
        bad = 0
        for what, ok, said in check(a.game): bad += not ok; print('%s %s: %s' % ('ok  ' if ok else 'FAIL', what, said))
        return 1 if bad else 0
    b = Builder(a.game, tuple(a.languages.split(','))); out = a.out or a.modules and os.path.join(a.modules, b.id)
    if not out: ap.error('--out DIR/modules/%s, or --modules DIR/modules, is needed' % b.id)
    inside = os.path.abspath(out)
    while inside != os.path.dirname(inside):
        if os.path.isdir(os.path.join(inside, '.git')): ap.error('the module is the owner\'s game and is not built inside a repository: ' + inside)
        inside = os.path.dirname(inside)
    for k, v in b.write(out, [k for k in a.only.split(',') if k in KINDS], a.songs).items(): print('%-28s %d' % (k, v))
    print('\nThe module is in %s\nTo walk its first map: FFSeraph\'s program with  --module "%s"  (docs/modules/format.md)' % (out, out)); return 0


if __name__ == '__main__': sys.exit(main())
