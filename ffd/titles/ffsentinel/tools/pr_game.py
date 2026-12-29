#!/usr/bin/env python3
"""The six Pixel Remasters (Final Fantasy I to VI, one engine), Steam or Android: tables, texts, maps, scripts and what differs between two builds. Page: docs/games/pr-engine.md.

  python3 -B tools/pr_game.py GAME_FOLDER --check                               the claims of the page for this build (--all: open every bundle too)
  python3 -B tools/pr_game.py GAME_FOLDER --tables                              the tables, with rows and columns
  python3 -B tools/pr_game.py GAME_FOLDER --table monster [--row 5]             a table, names beside the numbers (--lang ja for another language)
  python3 -B tools/pr_game.py GAME_FOLDER --columns monster                      what the columns of a table mean
  python3 -B tools/pr_game.py GAME_FOLDER --special [LIST]                       the special cases that the program looks up by name: all lists, or the rows of one
  python3 -B tools/pr_game.py GAME_FOLDER --text MSG_JOB_NAME_01 | --find Garland
  python3 -B tools/pr_game.py GAME_FOLDER --map 20011                           a map: floors, ways, people, chests, squares that start something, scripts
  python3 -B tools/pr_game.py GAME_FOLDER --gaps                                what the words for scripts leave out
  python3 -B tools/pr_game.py GAME_FOLDER --script sc_e_0005 [--plain]          a script in words (--plain: the makers' names and numbers)
  python3 -B tools/pr_game.py GAME_FOLDER --against OTHER_FOLDER [--rows]       every table, text, map and script that differs from another build of the same game

GAME_FOLDER is a Steam folder (the one with GameAssembly.dll) or an unpacked Android package (the one with assets/aa). Standard library only, read-only; keep the output local.
Tables, commands, map objects and values carry the maker's own names; the names of values come from the game's own metadata (pr_meta.py)."""
import argparse, base64, collections, csv, functools, glob, hashlib, io, json, os, posixpath, re, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_bundle, pr_meta  # noqa: E402

with open(os.path.join(HERE, '..', 'data', 'pr_builds.json'), encoding='utf8') as f: BOOK = json.load(f)
with open(os.path.join(HERE, '..', 'data', 'pr_commands.json'), encoding='utf8') as f: COMMANDS = json.load(f)['commands']
with open(os.path.join(HERE, '..', 'data', 'pr_columns.json'), encoding='utf8') as f: COLUMNS = json.load(f)
with open(os.path.join(HERE, '..', 'data', 'pr_syscalls.json'), encoding='utf8') as f: SYSCALLS = json.load(f)
SERIAL = 'Assets/GameAssets/Serial/'; TABLES = SERIAL + 'Data/Master/'; TEXTS = SERIAL + 'Data/Message/'; MAPS = SERIAL + 'Res/Map/'
LANGS = ('ja', 'en', 'fr', 'de', 'it', 'es', 'pt', 'ru', 'ko', 'zhc', 'zht', 'th'); ROMAN = ('', 'I', 'II', 'III', 'IV', 'V', 'VI')
def plain(name): return re.sub('<IC_[A-Z]+>', '', name)                # a name without the sign before it


NAMED = {'condition': 'Last.Defaine.ConditionType', 'parameter': 'Last.Defaine.ParameterType', 'abilitykind': 'Last.Defaine.Master.AbilityType', 'pose': 'Last.Management.BattleAnimatorBase/SpriteEntityState'}
SILENT = ('bank', 'value', 'figure', 'line', 'name', 'is')
LAYERS = ['TileGroup/%sLayer' % x for x in ('Bottom', 'Ground', 'Upper', 'Ceil')] + ['WaterGroup/%sWater' % x for x in ('Bottom', 'Ground', 'Upper')]                      # what else there is (three names, in VI) are the makers' checks
SCRIPTS = {'field': MAPS + 'Map_', 'shared': MAPS + 'Map_Script/', 'battle': SERIAL + 'Res/Battle/BattleScript/', 'monster': SERIAL + 'Res/Battle/MonsterAI/'}
Table = collections.namedtuple('Table', 'name columns rows'); Floor = collections.namedtuple('Floor', 'name width height tile layers sheets collision attribute hidden objects scripts missing properties')
Layer = collections.namedtuple('Layer', 'name squares opacity shown')
Thing = collections.namedtuple('Thing', 'layer source name x y width height values'); Command = collections.namedtuple('Command', 'number name whole real words label comment')
Script = collections.namedtuple('Script', 'name segments locals commands')


class NoScript(ValueError): """A file named like a script that holds something else."""


class Catalogue:
    """Unity's list of assets (``catalog.json``, Addressables 1.16): ``assets`` {path: [bundle files, its own first]}."""
    def __init__(self, path):
        with open(path, encoding='utf8') as f: d = json.load(f)
        ids = d['m_InternalIds']; providers = d['m_ProviderIds']; keys, buckets, entries = (base64.b64decode(d[k]) for k in ('m_KeyDataString', 'm_BucketDataString', 'm_EntryDataString'))
        n, = struct.unpack_from('<i', buckets); p = 4; self.keys = []
        for _ in range(n): at, k = struct.unpack_from('<2i', buckets, p); self.keys.append((at, struct.unpack_from('<%di' % k, buckets, p + 8))); p += 8 + 4 * k
        if p != len(buckets): raise ValueError('catalogue: buckets end at %d of %d' % (p, len(buckets)))
        n, = struct.unpack_from('<i', entries)
        if len(entries) != 4 + 28 * n: raise ValueError('catalogue: %d entries in %d bytes' % (n, len(entries)))
        rows = [struct.unpack_from('<7i', entries, 4 + 28 * i) for i in range(n)]; self.assets = {}; self.bundles = set(); self.entries = n; self.key_bytes = keys
        for i, provider, needs, _h, _x, _k, _t in rows:
            if provider >= 0 and 'AssetBundleProvider' in providers[provider] or provider >= 0 and 'AssetPackBundle' in providers[provider]: self.bundles.add(ids[i].rsplit('/', 1)[-1])
            elif needs >= 0 and ids[i].startswith('Assets/'): self.assets.setdefault(ids[i], [ids[rows[j][0]].rsplit('/', 1)[-1] for j in self.keys[needs][1]])


def value(s):
    if s == 'None': return None
    try: return int(s)
    except ValueError: pass
    try: return float(s)
    except ValueError: return s


class Lines(dict):
    """{key: text} of one language; ``speaker(key)`` is who says it. A list of its own holds the speakers under the same keys."""
    who = {}
    def speaker(self, key): return self.who.get(key, '')


#: how a key of the special cases ends, and the table its number belongs to
SPECIAL = (('party_id', 'party'), ('ability_id', 'ability'), ('ability_ids', 'ability'), ('ability_table', 'ability'), ('ignore_magic_avoidance_ability', 'ability'), ('force_exec_ability', 'ability'), ('special_physics_ability', 'ability'), ('not_counter_ability_id', 'ability'), ('monster_id', 'monster'),
           ('content_id', 'content'), ('item_id', 'content'), ('weapon_id', 'weapon'), ('map_id', 'map'), ('condition_type', 'condition_type'), ('condition_ids', 'condition'), ('character_status_id', 'character_status'), ('job_id', 'job'), ('foot_id', 'foot_information'), ('asset_id', 'resident'))


class Game:
    def __init__(self, folder):
        self.folder = folder; steam = glob.glob(os.path.join(glob.escape(folder), '*_Data', 'StreamingAssets', 'aa', 'catalog.json')); phone = os.path.join(folder, 'assets', 'aa', 'catalog.json')
        if steam: self.platform = 'Steam'; self.aa = os.path.dirname(steam[0]); self.place = os.path.join(self.aa, 'StandaloneWindows64'); title = os.path.basename(steam[0].split('_Data' + os.sep)[0]); self.number = ROMAN.index(title.replace('FINAL FANTASY', '').strip() or 'I')
        elif os.path.isfile(phone):
            self.platform = 'Android'; self.aa = os.path.dirname(phone); self.place = os.path.join(folder, 'assets', 'assetpack')
            with open(os.path.join(folder, 'AndroidManifest.xml'), 'rb') as f: m = re.search(rb'android_googleplay\.FFPR([2-6]?)', f.read().replace(b'\0', b''))
            if not m: raise ValueError('an Android package, but of no Pixel Remaster')
            self.number = int(m.group(1) or 1)
        else: raise ValueError('no Pixel Remaster in ' + folder)
        self.name = 'Final Fantasy %s Pixel Remaster, %s' % (ROMAN[self.number], self.platform); self.catalogue = Catalogue(os.path.join(self.aa, 'catalog.json')); self.paths = {p.lower(): p for p in self.catalogue.assets}
        self._open = collections.OrderedDict()

    # files
    def bundle(self, name):
        if name in self._open: self._open.move_to_end(name); return self._open[name]
        b = self._open[name] = pr_bundle.Bundle(os.path.join(self.place, name))
        if len(self._open) > 12: self._open.popitem(False)
        return b

    def home(self, path):
        """The bundle that holds an asset."""
        path = self.paths[path.lower()]
        for n in self.catalogue.assets[path]:
            b = self.bundle(n)
            if path.lower() in b.assets: return b
        raise KeyError(path + ' is in none of its bundles')

    def has(self, path): return path.lower() in self.paths
    def raw(self, path): return self.home(path).text(path)
    def words(self, path): return self.raw(path).decode('utf-8-sig')
    def data(self, path): return json.loads(self.words(path))
    def under(self, start, end=''): start, end = start.lower(), end.lower(); return sorted(p for k, p in self.paths.items() if k.startswith(start) and k.endswith(end))

    # names of values
    @functools.cached_property
    def names(self): return pr_meta.Names(self.folder)

    @functools.lru_cache(None)
    def enum(self, name):
        try: return self.names.enum(name)
        except (KeyError, FileNotFoundError): return {}

    # tables and texts
    @functools.cached_property
    def tables(self): return [os.path.basename(p)[:-4] for p in self.under(TABLES, '.csv')]

    @functools.lru_cache(None)
    def table(self, name):
        rows = [r for r in csv.reader(io.StringIO(self.words(TABLES + name + '.csv'))) if any(r)]; head = rows[0] if rows else []
        for r in rows[1:]:
            if len(r) != len(head): raise ValueError('%s: a row of %d values under %d columns' % (name, len(r), len(head)))
        return Table(name, head, [dict(zip(head, map(value, r))) for r in rows[1:]])

    @functools.lru_cache(None)
    def rows(self, name): return {r['id']: r for r in self.table(name).rows if 'id' in r} if name in self.tables else {}

    @functools.lru_cache(None)
    def lists(self, lang):
        """{list: {key: text}} of a language: ``system``, ``story_mes`` (what is said), ``story_cha`` (who says it) and others."""
        out = {}
        for p in self.under(TEXTS, '_%s.txt' % lang):
            d = out[os.path.basename(p)[:-len(lang) - 5]] = {}
            for line in self.words(p).splitlines():
                if line: k, _t, v = line.partition('\t'); d[k] = v
        return out

    @functools.lru_cache(None)
    def lines(self, lang='en'):
        L = self.lists(lang); out = Lines(); out.who = L.get('story_cha', {})
        for n, d in L.items():
            if n != 'story_cha':
                for k, v in d.items():
                    if v or k not in out: out[k] = v
        return out

    def text(self, key, lang='en'): return self.lines(lang).get(key, '') if isinstance(key, str) else ''

    @functools.lru_cache(None)
    def title(self, table, i, lang='en'):
        """What a row is called: through ``content`` for things, magic and money, by its own name for the rest."""
        r = self.rows(table).get(i)
        if not r: return ''
        if table == 'content' and not self.text(r.get('mes_id_name'), lang): return self.enum('Last.Defaine.Content.ContentType').get(r['type_id'], '')
        if table == 'condition' and not self.text(r.get('mes_id_name'), lang): return self.enum('Last.Defaine.ConditionType').get(r['condition_type'], '')
        if table == 'monster_asset': return '%s_%s' % (r['group_name'], r['asset_name'])
        if table in ('item', 'weapon', 'armor', 'ability'): kind = {'item': 1, 'weapon': 2, 'armor': 3, 'ability': 4}[table]; c = self._contents.get((kind, i)); return self.text(c['mes_id_name'], lang) if c else ''
        for k in ('mes_id_name', 'map_title', 'area_name', 'script_name', 'asset_name', 'key_name'):
            if r.get(k): return self.text(r[k], lang) or str(r[k])
        return ''

    @functools.cached_property
    def _contents(self): return {(r['type_id'], r['type_value']): r for r in reversed(self.table('content').rows)}

    # what a column means and what its number leads to
    @functools.lru_cache(None)
    def enum_of(self, name): return {**{int(k): v for k, v in COLUMNS['lists'].get(name, {}).items()}, **self.enum(name.replace('#', str(self.number)))}

    @functools.cached_property
    def elements(self): return {int(k): v for k, v in COLUMNS['elements'][str(self.number)].items()}                 # each game counts them in its own way

    @staticmethod
    @functools.lru_cache(None)
    def column(table, name):
        """The entry of a column in data/pr_columns.json, or None. A # there stands for a counting number."""
        C = COLUMNS['tables'].get(table, {'columns': {}})['columns']
        return C.get(name) or next((e for k, e in C.items() if '#' in k and re.fullmatch(k.replace('#', '0*[0-9]+'), name)), None)

    @functools.lru_cache(None)
    def group(self, table, of='group_id'):
        """{number of a group: its rows} of a table that has groups."""
        out = {}
        for r in self.table(table).rows if table in self.tables else (): out.setdefault(r[of], []).append(r)
        return out

    def leads(self, kind, v):
        """Whether a number leads somewhere; None when its kind cannot tell."""
        what, _, to = kind.partition(':')
        if what == 'row': return v in self.rows(to)
        if what == 'group': return v in self.group(to)
        if what == 'type': return v in self.group(*to.split('.'))
        if what == 'list': return v in self.enum_of(to)
        if what == 'line': return v in self.lines('ja')
        if what == 'element': return v in self.elements
        return v == 1 if what == 'flag' else None

    def value(self, table, column, v, lang='en', row=None):
        """A value of a table in words, such as ``29: weak Flame, Water``; '' when there is nothing to add to the number."""
        e = self.column(table, column)
        if not e or v in (0, None, ''): return ''
        if e['kind'] == 'function': return self.function_value(row, column, v, lang) if row else ''
        if e['kind'] == 'content' and row: return self.title({1: 'item', 2: 'weapon', 3: 'armor', 4: 'ability', 7: 'command'}.get(row['type_id'], ''), v, lang)
        return self.shown(self.kind(e), v, lang)

    def shown(self, kind, v, lang='en'):
        what, _, to = kind.partition(':')
        if what == 'row': return self.function_words(v, lang) if to == 'function_group' else self.enum('Last.Defaine.ParameterType').get(self.rows(to).get(v, {}).get('parameter_type_id'), '') if to == 'parameter' else self.shown('list:Last.Defaine.Master.FunctionType', v) if to == 'function' else self.who(v, lang) if to == 'monster_party' else self.accepted(to, v, lang) if to in ('job_group', 'parts_group') else plain(self.title(to, v, lang))
        if what == 'list': return self.enum_of(to).get(v, '').lstrip('k')
        if what == 'line': return self.text(v, lang)
        if what == 'element': return self.elements.get(v, '')
        if what == 'group': return self.members(to, v, lang)
        return ', '.join(plain(self.title('command', r['command_id'], lang)) for r in self.group(*to.split('.')).get(v, ())) if what == 'type' else ''

    def who(self, party, lang='en'):
        r = self.rows('monster_party').get(party, {}); return ', '.join(plain(self.title('monster', r[k], lang)) for k in r if re.fullmatch(r'monster\d', k) and r[k])

    def accepted(self, table, v, lang='en'):
        """The jobs of a job_group, the slots of a parts_group."""
        n = [int(re.search(r'\d+', k)[0]) for k, x in self.rows(table).get(v, {}).items() if k != 'id' and x]
        return ', '.join(plain(self.title('job', i, lang)) if table == 'job_group' else 'slot %d' % i for i in n if table != 'job_group' or i in self.rows('job'))

    def members(self, table, v, lang='en'):
        """What stands in a group, in words."""
        rows = self.group(table).get(v, ()); w = lambda c, r: self.value(table, c, r[c], lang, r) or str(r[c]); out = {}
        if table == 'attribute_group':
            for r in rows: out.setdefault(w('type_id', r) if r['type_id'] else '', []).append(w('attribute_id', r))
            return '; '.join((k + ' ' if k else '') + ', '.join(x) for k, x in out.items())
        if table == 'erase_condition_group':
            for r in rows:
                if r['condition_id'] and r['erase_condition']: out.setdefault(w('condition_id', r), []).append(w('erase_condition', r))
            return '; '.join('%s drives out %s' % (k, ', '.join(x)) for k, x in out.items())
        if table == 'parameter_group': return ', '.join('%s %d%s' % (w('parameter_id', r), r['value'], '' if r['vertical_id'] == 1 else ' (way %d)' % r['vertical_id']) for r in rows)
        if table in ('growth_curve', 'exp_table'): return '%d levels' % len(rows)
        c, rate = {'condition_group': ('condition_id', 'invocation_rate'), 'ability_random_group': ('ability_id', 'invocation_rate'), 'ability_group': ('type_id', None), 'battle_flag_group': ('battle_flag_id', None), 'monster_flag_group': ('monster_flag_id', None), 'content_flag_group': ('content_flag_id', None), 'species_group': ('species_id', None), 'weapon_group': ('weapon_id', None), 'habitat_asset': ('asset_name', None)}[table]
        return ', '.join(w(c, r) + (' %d %%' % r[rate] if rate and r[rate] not in (0, 100) else '') for r in rows)

    def function_words(self, v, lang='en'):
        """What a function_group does: up to three functions with their values."""
        r = self.rows('function_group').get(v); out = []
        for k in ('1', '2', '3') if r else ():
            f = r['function%s_id' % k]
            if f:
                e = COLUMNS['functions'].get(str(self.rows('function').get(f, {}).get('type_id')), {}); x = [(e.get('value%d' % j), r['function%s_value%d' % (k, j)]) for j in (1, 2, 3)]
                out.append(e.get('does', 'function %d' % f) + ''.join((', ' if i else ': ') + (self.chosen(m, n, lang) or str(n)) for i, (m, n) in enumerate((m, n) for m, n in x if n)))
        return '; '.join(out)

    def function_value(self, row, column, v, lang='en'):
        k, j = re.fullmatch(r'function(\d)_value(\d)', column).groups(); e = COLUMNS['functions'].get(str(self.rows('function').get(row['function%s_id' % k], {}).get('type_id')), {}).get('value' + j); return self.chosen(e, v, lang)

    def chosen(self, e, v, lang='en'): return '' if not e else e['values'].get(str(v), '') if e['kind'] == 'choice' else self.shown(self.kind(e), v, lang)

    # maps
    @functools.cached_property
    def maps(self): return [p.split('/')[-2] for p in self.under(MAPS + 'Map_', '/package.json')]

    @functools.lru_cache(32)
    def package(self, name): return self.data('%s%s/package.json' % (MAPS, name))

    def floors(self, name): return [m['name'] for m in self.package(name)['map'] if m['tilemap']]
    def lost(self, name): """Floors that a package names with nothing behind them."""; return [m['name'] for m in self.package(name)['map'] if not m['tilemap']]
    def beside(self, name, ref): """The path of a file that a map names, which may lie with another map (``../Map_40007/...``)."""; return posixpath.normpath('%s%s/%s' % (MAPS, name, ref))

    def floor(self, name, which=None):
        """One floor of a map package, with its layers of squares, what blocks, what lies on it and its scripts."""
        spec = next(m for m in self.package(name)['map'] if m['tilemap'] and which in (None, m['name'])); at = '%s%s/' % (MAPS, name); t = self.data(at + spec['tilemap'] + '.json'); w, h = t['width'], t['height']; layers = []; things = []; missing = []; own = {}
        def walk(node, path):
            for l in node.get('layers', ()):
                here = path + (l.get('name', ''),)
                for x in l.get('properties') or (): own['/'.join(here) + '.' + x['name']] = x['value']
                if 'layers' in l: walk(l, here)
                elif l.get('type') == 'tilelayer':
                    if len(l['data']) != l['width'] * l['height']: raise ValueError('%s: layer %s has %d squares' % (spec['name'], here[-1], len(l['data'])))
                    layers.append(Layer('/'.join(here), l['data'], l.get('opacity', 1), l.get('visible', True)))
        walk(t, ())
        def grid(key):
            ref = spec.get(key) or spec['tilemap'].rsplit('/', 1)[0] + '/' + key
            if not self.has(at + ref + '.json'): return {}
            out = {}
            def go(node):
                for l in node.get('layers', ()):
                    if 'layers' in l: go(l)
                    elif 'data' in l:
                        if len(l['data']) != l['width'] * l['height']: raise ValueError('%s: %s has %d squares' % (spec['name'], l['name'], len(l['data'])))
                        out[l['name']] = l['data']
            go(self.data(at + ref + '.json')); return out
        for source, ref in [('', spec.get('entity_default'))] + [(e['name'], e['asset']) for e in spec.get('entity', ())]:
            if not ref: continue
            if not self.has(at + ref + '.json'): missing.append(ref); continue
            def go(node):
                for l in node.get('layers', ()):
                    if 'layers' in l: go(l)
                    for o in l.get('objects', ()):
                        x, y, a, b = o['x'], o['y'], o.get('width', 0), o.get('height', 0); things.append(Thing(l['name'], source, o.get('name', ''), x, y - b if 'gid' in o else y, a, b, {p['name']: p['value'] for p in o.get('properties') or ()}))
            go(self.data(at + ref + '.json'))
        return Floor(spec['name'], w, h, t['tilewidth'], layers, t['tilesets'], grid('collision'), grid('attribute'), grid('hidden_passage'), things, [(s['name'], at + s['asset'] + '.json') for s in spec.get('script', ())], missing, own)

    # scripts
    def scripts(self, kind=None): return [p for k, start in SCRIPTS.items() if kind in (None, k) for p in self.under(start, '.json') if os.path.basename(p).startswith('sc_') and (k != 'field' or '/Map_Script/' not in p)]

    def script(self, path):
        if '/' not in path:
            m = [p for p in self.scripts() if os.path.basename(p)[:-5].lower() == path.lower()]
            if not m: raise KeyError(path)
            path = m[0]
        d = self.data(path)
        if 'Mnemonics' not in d: raise NoScript(path)
        C = []; end = 0                                    # a few old scripts leave out empty operands, and the table of segments
        for i, m in enumerate(d['Mnemonics']): o = m.get('operands') or {}; C.append(Command(i, m['mnemonic'], *(o.get(k, []) for k in ('iValues', 'rValues', 'sValues')), m.get('label', ''), m.get('comment', '')))
        parts = d['Segments'] if 'Segments' in d else [{'Label': '', 'EntryPoint': d['EntryPoint'], 'Count': len(C)}]    # their Count is that of the segments: 1
        for s in parts:
            if s['EntryPoint'] != end: raise ValueError('%s: segment %s begins at %d, not %d' % (path, s['Label'], s['EntryPoint'], end))
            end += s['Count']
        if end > len(C): raise ValueError('%s: segments end at %d of %d' % (path, end, len(C)))                 # some have an Exit or two behind the last segment
        return Script(os.path.basename(path)[:-5], [(s['Label'], s['EntryPoint'], s['Count']) for s in parts], dict(zip(d.get('ScriptLocal', ()), d.get('ScriptLocalValue', ()))), C)

    def told(self, script, lang='en', plain=False):
        """A script in words, a line for each command (``plain``: the makers' names and numbers instead). The meanings: data/pr_commands.json."""
        start = {at: n for n, at, _c in script.segments}; start.setdefault(sum(c for _n, _a, c in script.segments), '(behind the last segment)')
        for c in script.commands:
            if start.get(c.number): yield '%s:' % start[c.number]
            yield '%5d  %s%s' % (c.number, self.bare(c) if plain or c.name not in COMMANDS else self.worded(c, start, lang), '   # ' + c.comment if c.comment else '')

    @staticmethod
    def bare(c):
        whole, real, words = (list(v) for v in (c.whole, c.real, c.words))
        for v, empty in ((whole, 0), (real, 0), (words, '')):
            while v and v[-1] == empty: v.pop()
        return ' '.join([c.name] + [str(x) for x in whole] + ['%g' % x for x in real] + [repr(x) for x in words])

    def said(self, key, lang='en'):
        L = self.lines(lang)
        if key not in L: return repr(key)
        who = L.speaker(key); return '"%s%s"' % (who + ': ' if who else '', L[key].replace('\\n', ' / '))

    def routine(self, c):
        """(method, entry) of the routine that a SysCall or SysCallBattleAI names, by the table of this game's program (data/pr_syscalls.json); (None, None) when the program has no routine of that name."""
        name = c.words[0] if c.words else ''
        if c.name == 'SysCallBattleAI': return (name, SYSCALLS['ai'][name]) if name in SYSCALLS['ai'] and self.runs('Last.Interpreter.Instructions.BattleAI::' + name) else (None, None)
        m = SYSCALLS['names'][str(self.number)].get('%08x' % zlib.crc32(name.encode('utf8'))); return (m, SYSCALLS['routines'][m]) if m else (None, None)

    def called(self, c, start=(), lang='en'):
        """A SysCall in words: the routine by the makers' name for its method, what it does, the numbers it is given, and the variable that scripts test after it."""
        m, e = self.routine(c); given = ['%s%d=%s' % (k, i, '%g' % v if isinstance(v, float) else v) for k, vs in (('i', c.whole), ('r', c.real), ('s', c.words)) for i, v in enumerate(vs) if v not in (0, '') and (k, i) != ('s', 0)]
        if not e: return '%s: no routine of this name in the program of this game | %s' % (c.name, ', '.join([repr(c.words[0] if c.words else '')] + given))
        if e.get('operands'): return self.worded(c, start, lang, e).replace(c.name + ':', '%s %s:' % (c.name, m), 1)
        read = set(e.get('reads', ())); told = [g if g.split('=')[0] in read or g[0] in e.get('counted', '') or c.name == 'SysCallBattleAI' else g + ' (no read of it found)' for g in given]
        return '%s %s: %s%s%s%s' % (c.name, m, e['does'], {'NAME': ' (by its name)', 'OPEN': ' (open)'}.get(e['sure'], ''), ' | ' + ', '.join(told) if told else '', ' | then ' + e['then'] if e.get('then') else '')

    def worded(self, c, start=(), lang='en', e=None):
        """One command in words. What its entry does not explain stands at the end as ?i4=1, so nothing is lost."""
        if e is None and c.name in ('SysCall', 'SysCallBattleAI'): return self.called(c, start, lang)
        e = e or COMMANDS[c.name]; out = []; sign = False; left = {(k, i): v for k, vs in (('i', c.whole), ('r', c.real), ('s', c.words)) for i, v in enumerate(vs) if v not in (0, '')}
        for o in e.get('operands', ()):
            at = o['at'][0], int(o['at'][1:]); v = left.pop(at, None); kind = self.kind(o)
            if v is None:
                if not o.get('zero'): continue
                v = '' if at[0] == 's' else 0
            if kind in ('unread', 'beside'): continue
            if kind == 'yes': out.append(o['is'] if v else 'not: ' + o['is'])
            elif kind == 'index': out[-1] += '[%s]' % v                                             # the store stands before it
            else:
                t = o['values'].get(str(v), '%s?' % v) if kind == 'choice' else self.named(kind, v, c, start, lang)
                if o['is'] not in SILENT and kind not in ('operator', 'step'): t = '%s %s' % (o['is'], t)
                if out and (kind == 'operator' or sign): out[-1] += ' ' + t
                else: out.append(t)
            sign = kind == 'operator'
        for k in ('acts', 'times'):
            if k in e:
                ids = [(i, v) for i, v in enumerate(c.whole) if i >= e[k] and v]; w = {i: left.pop(('r', i), 0) for i, _v in ids}
                for i, _v in ids: left.pop(('i', i))
                out.append(', '.join(self.named('ability', v, c, start, lang) + (' %s%g' % ('times ' if k == 'times' else 'weight ', w[i]) if w[i] else '') for i, v in ids) or 'nothing')
        if e.get('lines'): out += [self.said(left.pop(k), lang) for k in sorted(k for k in left if k[0] == 's')]
        if not e.get('rest'): out += ['?%s%d=%s' % (k, i, v) for (k, i), v in left.items()]
        return '%s: %s%s' % (c.name, e['does'], ' | ' + ', '.join(out) if out else '')

    def resident(self, asset, lang='en'):
        """The figure of a character that is always loaded. Its number is no character's number (FF4: 1 Cecil as paladin, 6 as dark knight, 5 Edge)."""
        if not hasattr(self, '_resident'): self._resident = {r['asset_id']: r['character_id'] for r in self.data('Assets/GameAssets/Serial/Data/Misc/serial_misc_assets.json')['resident_characters'] if r['is_corps']}
        t = self.title('character_status', self._resident.get(asset), lang) if asset in self._resident else ''; return 'resident figure %d%s' % (asset, ' (%s)' % t if t else '')

    def special(self):
        """The special cases of this game: {list: whatever it holds} (words and askers in data/pr_special.json)."""
        return self.data('Assets/GameAssets/Serial/Data/Misc/serial_misc_assets.json')

    def special_rows(self, name, lang='en'):
        """The rows of one list of special cases as [[(key, value, words)]]; what lies deeper stands with its keys joined by a dot."""
        def words(k, v):
            table = next((t for part, t in SPECIAL if k.split('.')[-1].endswith(part)), None)
            if isinstance(v, bool) or not str(v).lstrip('-').isdigit() or table is None: return ''
            v = int(v); g = self
            if table == 'party': r = g.rows('monster_party').get(v, {}); c = collections.Counter(plain(g.title('monster', r.get('monster%d' % k), lang)) for k in range(1, 10) if r.get('monster%d' % k)); return ', '.join('%s%s' % (m, ' x %d' % n if n > 1 else '') for m, n in c.items())
            if table == 'condition_type': return next((plain(g.title('condition', i, lang)) for i, r in g.rows('condition').items() if r['condition_type'] == v and plain(g.title('condition', i, lang))), '')
            if table == 'resident': return g.resident(v, lang).partition('(')[2].rstrip(')')
            return plain(g.title(table, v, lang))
        def flat(v, at=''):
            if isinstance(v, dict): return [x for k, w in v.items() for x in flat(w, at + '.' + k if at else k)]
            if isinstance(v, list): return [x for i, w in enumerate(v, 1) for x in (flat(w, at) if len(v) == 1 or not isinstance(w, dict) else flat(w, '%s %d' % (at, i)))]
            return [(at, v, words(at, v))]
        v = self.special()[name]; return [flat(x, '' if isinstance(x, dict) else name.replace('_list', '')) for x in (v if isinstance(v, list) else [v])]

    def runs(self, method):
        """Whether the program has the method Class::Name (one name is spelled with a small letter in three games)."""
        c, m = method.split('::'); N = self.names; return c in N.index and m.lower() in (x.lower() for x in N.methods(N.index[c]))

    def kind(self, o): return o.get('kind in', {}).get(str(self.number), o['kind'])

    def named(self, kind, v, c=None, start=(), lang='en'):
        """The value of an operand in words."""
        def of(table, title=None): t = self.title(table, v, lang) if title is None else title; t = plain(t); return '%s (%s)' % (v, t) if t else str(v)
        if kind == 'time': return '%g s' % v if v >= 0 else '%g s without waiting' % -v
        if kind == 'step': return '-> %s%s' % (v, ' ' + start[v] if v in start else '')
        if kind == 'value': return '%s[%s]' % (c.words[2], v) if len(c.words) > 2 and c.words[2] not in ('', 'imm') else str(v)
        if kind == 'bank': return str(v)
        if kind == 'line': return self.said(v, lang)
        if kind == 'speed': return 'its own' if v < 0 else self.enum('FieldEntityConstants/FieldSpriteSpeedID').get(v, str(v))
        if kind == 'times': return 'again and again' if v < 0 else str(v)
        if kind == 'layer': return 'all' if v == -1 else self.enum('Last.Interpreter.Instructions.Puppet/MapLayers').get(v, str(v)).lstrip('k')
        if kind == 'figure' or kind == 'place' and len(c.whole) > 1 and c.whole[1] == 1: return 'the leader' if v == -1010 else 'member %d' % (-1000 - v) if v <= -1001 else self.resident(-v, lang) if v < 0 else 'figure %d' % v if v else 'the player'
        if kind == 'character': return {0: 'the party', -1: 'all', -2: 'nobody'}.get(v) or of('character_status')
        if kind == 'map': m = self.rows('map').get(v, {}); return of('map', ', '.join(x for x in (m.get('map_name'), self.text(m.get('map_title'), lang)) if x))
        if kind == 'party': r = self.rows('monster_party').get(v, {}); return of('monster_party', ', '.join(self.title('monster', r[k], lang) for k in r if re.fullmatch(r'monster\d', k) and r[k]))
        if kind == 'product': return of('product', self.title('content', self.rows('product').get(v, {}).get('content_id'), lang))
        if kind == 'song': return of('bgm_asset', next((self.text(r['message_id'], lang) for r in (self.table('sound_player_list').rows if 'sound_player_list' in self.tables else ()) if r['bgm_asset_id'] == v), None))
        if kind == 'conditionrow': return of('condition', self.title('condition', v, lang) or self.enum(NAMED['condition']).get(self.rows('condition').get(v, {}).get('condition_type'), ''))
        if kind == 'vehicle': return of('transportation', self.enum('Last.Interpreter.Instructions.SystemCall.Current/TransportationList').get(v, ''))
        if kind == 'element': return of('', self.elements.get(v, ''))
        if kind in NAMED: return of('', self.enum(NAMED[kind]).get(v, ''))
        if kind in ('monster', 'content', 'ability', 'item', 'sound'): return of('se_asset' if kind == 'sound' else kind)
        return '%g' % v if isinstance(v, float) else str(v)

    def seen(self, t, tile=16, lang='en'):
        """One thing on a map in words."""
        v = t.values; kind = self.enum('MapConstants/ObjectType').get(v.get('object_type'), v.get('object_type')); out = []
        if v.get('map_id'): m = self.rows('map').get(v['map_id'], {}); out.append('to %s%s, point %s' % (m.get('map_name', v['map_id']), ' (%s)' % self.text(m.get('map_title'), lang) if self.text(m.get('map_title'), lang) else '', v.get('point_id')))
        if v.get('content_id'): out.append('%s x%s' % (self.title('content', v.get('content_id'), lang), v.get('content_num')) + (', flag %d' % v['flag_id'] if v.get('flag_id') else ''))
        if v.get('product_group_id'): out.append('sells ' + ', '.join(self.title('content', r['content_id'], lang) for r in self.table('product').rows if r['group_id'] == v['product_group_id']))
        if v.get('asset_id'): out.append('looks like ' + str(self.rows('mapobject').get(v['asset_id'], {}).get('asset_name', v['asset_id'])))
        if v.get('script_id'): out.append('script ' + str(self.rows('script').get(v['script_id'], {}).get('script_name', v['script_id'])))
        for k in ('message_key', 'title_id'):
            if v.get(k): out.append('"%s"' % self.text(v[k], lang).replace('\\n', ' / '))
        return '%3d,%-3d %-12s %s%s%s' % (t.x // tile, t.y // tile, kind, t.name, ' [%s]' % t.source if t.source else '', ': ' + '; '.join(out) if out else '')


def loose(G):
    """{(table, column): numbers and keys that lead to no row, group, name or text}, over all tables."""
    out = collections.Counter()
    for t in G.tables:
        T = G.table(t); E = [(c, G.kind(e)) for c in T.columns for e in [G.column(t, c)] if e and e['kind'].partition(':')[0] in ('row', 'group', 'type', 'list', 'line', 'flag', 'element')]
        for c, kind in E: out[t, c] += sum(m for v, m in collections.Counter(r[c] for r in T.rows).items() if v not in (0, None, '') and not G.leads(kind, v))
    return +out


def gaps(G):
    """What the words of data/pr_commands.json leave out in the scripts of a build: commands and operands without an entry, commands whose method the program does not have, operands still open, and numbers that lead nowhere (no such row, line, script or step).
    Of SysCall: ``routines`` are names for which the program has no routine, ``idle`` numbers that a routine is given and does not read, ``told`` those that are explained."""
    out = {k: collections.Counter() for k in ('commands', 'methods', 'operands', 'open', 'nowhere', 'routines', 'idle', 'told')}; has = {}; names = {os.path.basename(p)[:-5].lower() for p in G.scripts()}; lines = G.lines('ja'); kinds = {'conditionrow': 'condition', 'character': 'character_status', 'party': 'monster_party', 'song': 'bgm_asset', 'sound': 'se_asset', 'vehicle': 'transportation'}; n = 0
    for p in G.scripts():
        try: s = G.script(p)
        except NoScript: continue
        for c in s.commands:
            n += 1; e = COMMANDS.get(c.name)
            if not e: out['commands'][c.name] += 1; continue
            if c.name not in has: has[c.name] = G.runs('Last.Interpreter.Instructions.' + e['method'])
            if not has[c.name]: out['methods'][c.name] += 1
            told = {o['at']: o for o in e.get('operands', ())}
            if c.name in ('SysCall', 'SysCallBattleAI'):                # the routine decides what the numbers are
                m, r = G.routine(c)
                if not r: out['routines'][c.name, c.words[0] if c.words else ''] += 1; continue
                if c.name == 'SysCall' and m not in has: has[m] = G.runs('Last.Interpreter.Instructions.SystemCall.Current::' + m)
                if c.name == 'SysCall' and not has[m]: out['methods'][m] += 1
                for k, vs in (('i', c.whole), ('r', c.real), ('s', c.words[1:])):
                    for i, v in enumerate(vs, k == 's'):
                        if v not in (0, ''): out['open' if '%s%d' % (k, i) in r.get('reads', ()) and not r.get('numbers') or k in r.get('counted', '') and not r.get('numbers') or c.name == 'SysCallBattleAI' and not r.get('operands') else 'told' if r.get('numbers') or r.get('operands') else 'idle'][m, k + str(i)] += 1
                continue
            for k, vs in (('i', c.whole), ('r', c.real), ('s', c.words)):
                for i, v in enumerate(vs):
                    o = told.get('%s%d' % (k, i)); kind = G.kind(o) if o else 'line' if k == 's' and e.get('lines') else 'ability' if k == 'i' and any(x in e and i >= e[x] for x in ('acts', 'times')) else 'weight' if k == 'r' and any(x in e and i >= e[x] for x in ('acts', 'times')) else None
                    if v in (0, '') and kind != 'step': continue
                    if kind is None:
                        if not e.get('rest'): out['operands'][c.name, k + str(i)] += 1
                    elif kind == 'open': out['open'][c.name, k + str(i)] += 1
                    elif kind == 'step': bad = not 0 <= v < len(s.commands)
                    elif kind == 'script': bad = v.lower() not in names
                    elif kind == 'line': bad = v not in lines
                    elif kind == 'character' and v in (-1, -2): continue
                    elif kind in NAMED: bad = v not in G.enum(NAMED[kind])
                    elif kind == 'element': bad = v not in G.elements
                    elif kind in kinds or kind in ('map', 'monster', 'content', 'product', 'ability', 'item'): bad = v not in G.rows(kinds.get(kind, kind))
                    elif kind == 'choice': bad = str(v) not in o['values']
                    else: continue
                    if kind not in (None, 'open') and bad: out['nowhere'][c.name, k + str(i), v] += 1
    return n, out


def differences(A, B, langs=('en', 'ja')):
    """What two builds of a game do not share: {'tables': ..., 'texts': ..., 'maps': ..., 'scripts': ...}."""
    if A.number != B.number: raise ValueError('two different games')
    out = {'tables': {}, 'texts': {}, 'maps': {}, 'scripts': {}}
    for n in sorted(set(A.tables) | set(B.tables)):
        if n not in A.tables or n not in B.tables: out['tables'][n] = 'only in ' + (A.platform if n in A.tables else B.platform); continue
        a, b = A.table(n), B.table(n); same = [c for c in a.columns if c in b.columns]; x, y = ({r['id'] if 'id' in r else i: r for i, r in enumerate(t.rows)} for t in (a, b)); changed = {i: {c: (y[i][c], x[i][c]) for c in same if x[i][c] != y[i][c]} for i in x if i in y}; changed = {i: c for i, c in changed.items() if c}
        new, gone = [i for i in x if i not in y], [i for i in y if i not in x]; columns = [c for c in a.columns + b.columns if c not in same]
        if changed or new or gone or columns: out['tables'][n] = {'changed': changed, 'new': new, 'gone': gone, 'columns': columns}
    for l in langs:
        a, b = ({(n, k): v for n, d in G.lists(l).items() for k, v in d.items()} for G in (A, B)); out['texts'][l] = {'changed': {k: (b[k], a[k]) for k in a if k in b and a[k] != b[k]}, 'new': [k for k in a if k not in b], 'gone': [k for k in b if k not in a]}
    for n in sorted(set(A.maps) | set(B.maps)):
        if n not in A.maps or n not in B.maps: out['maps'][n] = 'only in ' + (A.platform if n in A.maps else B.platform); continue
        for f in sorted(set(A.floors(n)) | set(B.floors(n))):
            if f not in A.floors(n) or f not in B.floors(n): out['maps'][f] = 'only in ' + (A.platform if f in A.floors(n) else B.platform); continue
            a, b = A.floor(n, f), B.floor(n, f); d = {}
            if (a.width, a.height) != (b.width, b.height): d['size'] = ((b.width, b.height), (a.width, a.height))
            else:
                x, y = ({l.name: l.squares for l in f.layers} for f in (a, b)); none = [0] * (a.width * a.height)
                for what, p, q in (('squares', x, y), ('collision', a.collision, b.collision), ('attribute', a.attribute, b.attribute), ('hidden', a.hidden, b.hidden)):
                    k = sum(i != j for l in set(p) | set(q) for i, j in zip(p.get(l, none), q.get(l, none)))
                    if k: d[what] = k
            x, y = (collections.Counter((t.source, t.name, t.x, t.y, json.dumps(t.values, sort_keys=True)) for t in g.objects) for g in (a, b))
            if x != y: d['things'] = (sum((y - x).values()), sum((x - y).values()))
            if d: out['maps'][f] = d
    a, b = ({p.lower(): p for p in G.scripts()} for G in (A, B))
    def alike(G, p):
        try: s = G.script(p); return s.segments, [(c.name, c.whole, c.real, c.words) for c in s.commands]
        except NoScript: return G.data(p)
    out['scripts'] = {'new': [a[k] for k in a if k not in b], 'gone': [b[k] for k in b if k not in a], 'changed': [a[k] for k in a if k in b and A.raw(a[k]) != B.raw(b[k]) and alike(A, a[k]) != alike(B, b[k])]}
    return out


def figures(G):
    """What a build holds, counted by reading every table, text, map and script of it to the end."""
    with open(os.path.join(G.aa, 'catalog.json'), 'rb') as f: out = {'catalogue': hashlib.sha256(f.read()).hexdigest()}
    out['bundles'] = sum(f.endswith('.bundle') for f in os.listdir(G.place)); out['absent'] = len(G.catalogue.bundles - set(os.listdir(G.place))); out['tables'] = [len(G.tables), sum(len(G.table(t).rows) for t in G.tables)]
    n = {sum(map(len, G.lists(l).values())) for l in LANGS}; out['lines'] = n.pop() if len(n) == 1 else sorted(n); floors = things = lost = 0; kinds, stops, ground = set(), set(), set(); check = set()
    for m in G.maps:
        lost += len(G.lost(m))
        for f in G.floors(m):
            F = G.floor(m, f); floors += 1; things += len(F.objects); kinds.update(t.values.get('object_type') for t in F.objects); check.update(l.name for l in F.layers if l.name not in LAYERS)
            for d in F.collision.values(): stops.update(d)
            for d in F.attribute.values(): ground.update(d)
    out['maps'] = [len(G.maps), floors, lost]; out['things'] = things; out['kinds'] = sorted(k for k in kinds if k is not None); out['stops'] = sorted(stops); out['ground'] = sorted(ground - {0}); out['other layers'] = len(check)
    out['nameless'] = [k for k in out['kinds'] if k not in G.enum('MapConstants/ObjectType')] + [k for k in out['stops'] if k not in G.enum('MapConstants/CollisionId')]; out['ground without a row'] = [k for k in out['ground'] if k not in G.rows('foot_information')]
    n = c = no = behind = 0; used = set()
    for p in G.scripts():
        try: s = G.script(p)
        except NoScript: no += 1; continue
        n += 1; c += len(s.commands); used.update(x.name for x in s.commands); behind += sum(k for _n, _a, k in s.segments) < len(s.commands)
    out['scripts'] = [n, c, len(used)]; out['no scripts'] = no; out['behind'] = behind; return out


def checks(G, whole=False):
    book = BOOK['builds']['%d %s' % (G.number, G.platform)]; F = figures(G); same = lambda *k: all(F[x] == book[x] for x in k)
    yield 'the build that the page was written from (catalogue %s)' % book['catalogue'][:12], same('catalogue')
    yield 'all %d bundles that the catalogue names are there' % len(G.catalogue.bundles), not F['absent'] and same('bundles')
    yield '%d tables, %d rows, each as long as its head' % tuple(F['tables']), same('tables')
    yield '%s lines in each of twelve languages' % F['lines'], same('lines')
    yield '%d map packages, %d floors, every layer as large as its floor; %d floors named with nothing behind them' % tuple(F['maps']), same('maps')
    yield '%d things of %d kinds and %d values of what blocks, all with a name in the program' % (F['things'], len(F['kinds']), len(F['stops'])), not F['nameless'] and same('things', 'kinds', 'stops')
    yield '%d values of the ground, %s' % (len(F['ground']), 'every one a row of foot_information' if not F['ground without a row'] else 'of them %d without a row (%d to %d, open)' % (len(F['ground without a row']), F['ground without a row'][0], F['ground without a row'][-1])), same('ground', 'ground without a row')
    yield '%d scripts, %d commands of %d kinds, no segment beyond the end' % tuple(F['scripts']), same('scripts', 'no scripts', 'behind')
    if whole:
        n = 0
        for f in sorted(os.listdir(G.place)):
            if f.endswith('.bundle'): b = pr_bundle.Bundle(os.path.join(G.place, f)); [b.read(i) for i, kind in b.objects.items() if kind in (28, 49, 142, 213, 687078895)]; n += 1
        yield 'all %d bundles open; every text, picture and sprite in them read to its last byte' % n, n == book['bundles']


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game')
    for x in ('--check', '--all', '--tables', '--rows', '--plain', '--gaps'): a.add_argument(x, action='store_true')
    a.add_argument('--special', nargs='?', const='', metavar='LIST', help='the special cases that the programs look up: all lists, or the rows of one')
    for x in ('--table', '--columns', '--text', '--find', '--map', '--script', '--against'): a.add_argument(x)
    a.add_argument('--row', type=int); a.add_argument('--lang', default='en', choices=LANGS); q = a.parse_args(); G = Game(q.game); print(G.name)
    if q.check:
        bad = 0
        for t, ok in checks(G, q.all): print('PASS' if ok else 'FAIL', t); bad += not ok
        return bad
    if q.tables:
        for t in G.tables: T = G.table(t); print('%-28s %5d rows  %s' % (t, len(T.rows), ' '.join(T.columns)))
    if q.special is not None:
        with open(os.path.join(HERE, '..', 'data', 'pr_special.json'), encoding='utf-8') as f: B = json.load(f)['lists']
        have = G.special()
        for k in ([q.special] if q.special else have):
            e = B.get(k, {'words': 'OPEN', 'asked_by': []}); v = have[k]; print('%-42s %4s  %s' % (k, len(v) if isinstance(v, (list, dict)) else v if len(str(v)) < 5 else '...', e['words']))
            if q.special:
                print('asked by ' + ', '.join(e['asked_by'])); [print('  ' + ', '.join('%s %s%s' % (a, b, ' (%s)' % c if c else '') for a, b, c in row)) for row in G.special_rows(k, q.lang)]
        return
    if q.columns:
        t = COLUMNS['tables'][q.columns]; print('%s: %s' % (q.columns, t['is']))
        for c in G.table(q.columns).columns:
            e = G.column(q.columns, c); print('  %-32s %s' % (c, '%s | %s%s' % (G.kind(e), e['is'], {'NAME': ' (by its name only)', 'OPEN': ' (open)'}.get(e.get('sure'), '')) if e else 'the row' if c in ('id', 'ID') else 'OPEN'))
    if q.table:
        for r in G.table(q.table).rows:
            if q.row in (None, r.get('id')): print(r.get('id', '-'), plain(G.title(q.table, r.get('id'), q.lang)), '|', ', '.join('%s %s%s' % (k, v, ' (%s)' % w if w else '') for k, v in r.items() if v not in (0, None) and k != 'id' for w in [G.value(q.table, k, v, q.lang, r)]))
    if q.text: print((G.lines(q.lang).speaker(q.text) + ': ').lstrip(': ') + G.text(q.text, q.lang))
    if q.find:
        for k, v in G.lines(q.lang).items():
            if q.find.lower() in v.lower(): print(k, G.lines(q.lang).speaker(k), '|', v)
    if q.map:
        m = next(m for m in G.maps if m.lower().endswith(q.map.lower()))
        for f in G.floors(m):
            F = G.floor(m, f); row = next((r for r in G.table('map').rows if r['map_name'] == f), {}); print('\n%s %s: %d by %d, layers %s' % (f, G.text(row.get('map_title'), q.lang), F.width, F.height, ', '.join(l.name.split('/')[-1] + ('' if l.shown else ' (hidden in the editor)') for l in F.layers)))
            for t in F.objects: print('  ', G.seen(t, F.tile, q.lang))
            if F.scripts: print('   scripts', ', '.join(n for n, _p in F.scripts))
            if F.missing: print('   named but not there', ', '.join(F.missing))
    if q.gaps:
        L = loose(G); print('columns without a meaning:', [(t, c) for t in G.tables for c in G.table(t).columns if c not in ('id', 'ID') and not G.column(t, c)]); print('numbers of tables that lead nowhere: %d' % sum(L.values()), ', '.join('%s.%s x%d' % (*k, m) for k, m in L.most_common(None if q.rows else 12)))
        n, out = gaps(G); print('%d commands' % n)
        for k, v in out.items(): print('%s: %d uses, %d kinds' % (k, sum(v.values()), len(v)), ', '.join('%s x%d' % (' '.join(map(str, x)) if isinstance(x, tuple) else x, m) for x, m in v.most_common(None if q.rows else 12)))
    if q.script:
        try: s = G.script(q.script)
        except (KeyError, NoScript): sys.exit('no script %s in this game' % q.script)
        for line in G.told(s, q.lang, q.plain): print(line)
    if q.against:
        O = Game(q.against); D = differences(G, O)
        for n, d in D['tables'].items():
            if isinstance(d, str): print('table', n, d); continue
            print('table %s: %d rows changed, %d new, %d gone%s; fields %s' % (n, len(d['changed']), len(d['new']), len(d['gone']), ', columns ' + ' '.join(d['columns']) if d['columns'] else '', ', '.join('%s %d' % x for x in collections.Counter(c for v in d['changed'].values() for c in v).most_common(8))))
            if q.rows:
                for i, v in d['changed'].items(): print('    ', i, G.title(n, i, q.lang), ', '.join('%s %s -> %s' % (c, *x) for c, x in v.items()))
        for l, d in D['texts'].items(): print('text %s: %d changed, %d new, %d gone' % (l, *(len(d[k]) for k in ('changed', 'new', 'gone'))))
        for m, d in D['maps'].items(): print('map', m, d if isinstance(d, str) else ', '.join('%s %s' % x for x in d.items()))
        print('scripts: %d changed, %d new, %d gone' % tuple(len(D['scripts'][k]) for k in ('changed', 'new', 'gone')))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
