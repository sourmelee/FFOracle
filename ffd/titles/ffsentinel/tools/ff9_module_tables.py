#!/usr/bin/env python3
"""The game's own tables of the module ff9 (module/1), written from your disc of Final Fantasy IX (PlayStation, USA).

  python3 -B tools/ff9_module_tables.py --plan                # the tables and their columns; needs no disc
  python3 -B tools/ff9_module_tables.py DISC --out FOLDER     # FOLDER/tables/NAME.json, icons/, sounds/, and the line for module.json
  python3 -B tools/ff9_module_tables.py --made-up 1 --out FOLDER   # the same tables with made-up numbers, for tests; needs no disc

A table of the module is a table of the programs under the name the schema gives it (schemas/ff9_psx.json), column for column, as tools/ff7_module_tables.py does it for VII: nothing is reckoned or left
out, so a rule of FFSeraph reads what the game's own routine reads, and `raw` gives a table of the program back from a table of the module: that is how the reference rules (tools/ff9_rules.py,
tools/ff9_use.py) run on a module, made up or real. Names and help lines are the disc's words; the module is the owner's game and stays on his machine. The look of the menus is painted by the game's
own routines (the bench of tools/r3000.py with the picture chip of tools/psx_gpu.py), its sounds are played by the game's own sound program (tools/ff9_sound.py, Driver).
Maps, figures and the manifest are written by FFOracle's tools/ff9_module.py, which calls this. Any of the four discs carries the tables; people, chests and songs of the module's places stand on disc 1. Evidence: docs/games/ff9-psx-tables.md,
docs/games/ff9-psx-menus.md. Read-only on the disc.
"""
import argparse
import json
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_module_tables as V
import ff9_encounters
import ff9_module_battles as B
import ff9_psx as X
import ff9_rules as R
import ff9_tables as Q
import ff9_use as U
import module_fights
import module_people
import module_songs
import module_ways

GAME = 'Final Fantasy IX'
#: the tables taken as they are, and what reads them
TABLES = {'levels': 'ff9-levels', 'experience': 'ff9-levels', 'items': 'ff9-equipment, ff9-abilities, ff9-use, ff9-shops', 'effects': 'ff9-use, ff9-battle', 'weapons': 'ff9-equipment, ff9-battle', 'defences': 'ff9-equipment', 'bonuses': 'ff9-equipment',
          'ability_points': 'ff9-abilities', 'support': 'ff9-abilities', 'actions': 'ff9-abilities, ff9-use, ff9-battle', 'statuses': 'ff9-battle', 'status_sets': 'ff9-equipment, ff9-battle', 'commands': 'ff9-abilities, ff9-battle',
          'command_lists': 'ff9-abilities, ff9-battle', 'command_sets': 'ff9-abilities, ff9-battle', 'trance_sets': 'ff9-battle', 'key_items': 'the story, not built yet', 'shops': 'ff9-shops', 'synthesis': 'ff9-shops'}
#: the twelve who can come along, in the order of their base values (80033964). `worn_by` is the bit of the items they may wear (801F8950 in 0/51), `learns` who gathers points of abilities (80034A30).
CHARACTERS = {'name': 'text', **{n: 'u8' for n in ('speed', 'strength', 'magic', 'spirit', 'stones', 'unknown5')}, 'worn_by': 'u16', 'learns': 'u8'}
#: how each joins: `set` is the set of commands (whose abilities are the 48 rows of `ability_points` from 48 x set on), `kind` the byte at 0Ah of the record, `worn` items (255 nothing), `average` 1 for
#: who joins at the average level of the others even if that is below their own (Eiko: 800333B0), `row` 1 in front, 0 behind (bit 9 of their word at 34h; guests stand in front [LOW])
STARTING = {'set': 'u8', 'kind': 'u8', 'level': 'u8', 'worn': 'list:u8', 'average': 'u8', 'row': 'u8'}
SETS = 0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 14                                                             # the first set of each: 80033964 the other way round
NEW_GAME = {'gil': 'u32', 'eidolons_cost_more': 'u8'}
#: a row for each number a script opens a shop with: below 32 a row of `shops`, from there on the bit of `synthesis.shops`; what it is and where, both empty where nothing opens it (the recipe's `shops`)
SHOP_NAMES = {'name': 'text', 'place': 'text'}
SHOPS = 40
#: All 256 numbers of an item lie in the bag; FFh is "nothing" in every list of the game. 99 of one is where 80027D84 stops.
BAG = ('items', 0, 255, 99),
#: IX's windows are filled with a woven pattern, not with four colours: `fill` is a square picture of icons/ laid over the window again and again from the filling's first dot. The first row is the look a
#: new game begins with, the others the player can choose.
LOOK = dict(V.LOOK, fill='text')
SPRITES, HAND = 0x800686D0, 1                                                                          # the list of the menus' small pictures (8 bytes each: u, v, colours, size, page), and the hand among them


def source(schema, what='the programs of the owner\'s disc, by schemas/ff9_psx.json'): return {'game': GAME, 'edition': schema['edition'], 'from': what}


def kind(field):
    of = field['type'].split('[')[0]
    if field.get('text'): return 'text'
    one = ('i' if of[0] == 's' else 'u') + of[1:]; return 'list:' + one if '[' in field['type'] else one


def columns(schema, name):
    out = {f['name']: kind(f) for f in schema['tables'][name]['fields']}
    if name == 'actions': out['help'] = 'text'
    return out


def schema(): return json.load(open(Q.SCHEMA, encoding='utf-8'))


PLAIN = str.maketrans('\u2018\u2019\u201c\u201d', "''" + '""')     # the game's bent marks: the second core's font draws them as wide as a letter
def table(name, cols, rows, src): return {'table': name, 'source': src, 'columns': cols, 'rows': rows}


def neutral(made, src, gil, more):
    """The tables that no program has in that form."""
    return {'new_game': table('new_game', NEW_GAME, [{'gil': gil, 'eidolons_cost_more': more}], src),
            'bag': table('bag', V.NEUTRAL['bag'][0], [dict(zip(('table', 'first', 'many', 'most'), row)) for row in BAG], src), 'starting_bag': table('starting_bag', V.NEUTRAL['starting_bag'][0], [], src)}


def shop_names(named, src): return table('shop_names', SHOP_NAMES, [{k: named.get(i, {}).get(k, '') for k in SHOP_NAMES} for i in range(SHOPS)], src)


def tables(disc, book=None, more=1):
    """{name: the table as the format writes it} from a disc (ff9_psx.Disc or Game); with a recipe also its places and the ways between them. `more`: the byte 18 of the scripts' memory, which makes eidolons cost four times as much; the scripts of Alexandria
    set it (field 100 at 2F3E), long before the Evil Forest."""
    t = Q.Tables(disc); src = source(t.schema); out = {}; start = U.Start(t)
    for name in TABLES:
        rows = t.rows(name); fields = t.tables[name]['fields']
        helps = [r['help'] for r in t.rows('action_helps')] if name == 'actions' else None
        made = [{f['name']: list(r[f['name']]) if isinstance(r[f['name']], tuple) else r[f['name']].replace('\n', ' ').strip() if f.get('text') else r[f['name']] for f in fields} for r in rows]
        if helps: [r.update(help=h.replace('\n', ' ').strip()) for r, h in zip(made, helps)]
        out[name] = table(name, columns(t.schema, name), made, src)
    out['items']['rows'][255].update(name='', help='')                                                   # no item: the number of an empty place
    base = t.rows('base')
    out['characters'] = table('characters', CHARACTERS, [{'name': start.names[i], **base[i], 'worn_by': 0x800 >> i, 'learns': int(i < 8)} for i in range(12)], src)
    rows = {R.WHO[w >> 12 & 31]: w >> 9 & 1 for w in start.looks}
    out['starting_characters'] = table('starting_characters', STARTING, [{'set': s, 'kind': start.kinds[i], 'level': 1, 'worn': list(start.worn[i]), 'average': int(i == 6), 'row': rows.get(i, 1)} for i, s in enumerate(SETS)], src)
    out.update(neutral(out, src, start.gil, more))
    battles = dict(src, **{'from': 'the battles of the owner\'s disc (folder 5), by tools/ff9_module_battles.py'}); out.update({n: table(n, B.PLAN[n][0], rows, battles) for n, rows in B.rows(disc).items()})
    if book and book.get('shops'): out['shop_names'] = shop_names({q['shop']: q for q in book['shops']}, dict(src, **{'from': 'the recipe: names and places by hand, which script opens which by tools/ff9_shops.py --places'}))
    if book and book.get('ways'): out.update(module_ways.of_recipe(book, book['module']['sources'][0]))
    if book and book.get('maps'):
        away = sorted({m['field'] for m in book['maps']} - set(disc.folders[4]))
        if away: raise ValueError('this disc does not hold the fields of the module (%s): give disc 1' % ', '.join(map(str, away)))
        out['encounters'] = table('encounters', ff9_encounters.COLUMNS, ff9_encounters.rows_of(disc, book), dict(src, **{'from': "the scripts of the fields of the owner's disc and the main program (tools/ff9_encounters.py)"}))
        out.update(dwellers(disc, book, src))
    for t in out.values(): t['rows'] = [{k: v.translate(PLAIN) if isinstance(v, str) else v for k, v in r.items()} for r in t['rows']]
    return out


def dwellers(disc, book, src):
    """The tables `people`, `talk`, `chests` and `fights`: what they say and hold from the scripts of their fields (ff9_script.py, ff9_scene.py)."""
    import ff9_scene
    import ff9_script
    lines, chests = {}, {}
    def said(p):
        """The pages of somebody: a text's first line is the speaker when the words behind it stand between quotation marks; `word`: which word of the field's list 0 is the name put in for `[word 0 of list 0]`."""
        t = lines.setdefault(p['field'], ff9_script.texts(disc, p['field'])); out = []
        for i in p['says']:
            whole = t.plain(i).strip(); name, _, rest = whole.partition('\n'); speaks = rest.startswith('\u201c')
            text = ' '.join((rest.strip('\u201c\u201d') if speaks else whole).split()); who = t.choices(0)[p['word']] if speaks and name == '[word 0 of list 0]' else name if speaks else ''
            if '[' in who + text: raise ValueError('field %d, text %d asks for something only the game knows: %s' % (p['field'], i, whole))
            out.append((who, text))
        return out
    def holds(c):
        if c['field'] not in chests: chests[c['field']] = {q['entry']: q for q in ff9_scene.treasures(ff9_script.of(disc, ff9_scene.F.FIELDS, c['field']))}
        q = chests[c['field']][c['entry']]; return {'mark': q['mark'], 'number': q['item'], 'count': max(1, q['count']), 'gil': q['gil']}
    talk = module_people.Talk(); fights = module_fights.of_recipe(book, src, lambda lines: said({'field': lines['field'], 'says': lines['texts'], 'word': lines.get('word', 0)}), talk)
    return {'fights': fights, **module_people.of_recipe(book, src, said, holds, talk)}


def songs(disc, book, folder, log=print):
    """The table `songs`, and the songs as files of FOLDER/music: played by the game's own sound program with the chip's echo, up to the place where they come round (tools/spu_song.py). A song takes about a quarter of a minute."""
    import ff9_sound
    rows = []
    for s in book['songs']:
        log('song %d, %s ...' % (s['number'], s['name'])); made = ff9_sound.Driver(disc, True).song(s['number'])
        rows.append({'number': s['number'], 'name': s['name'], **module_songs.keep(folder, s['file'], 44100, 2, made.samples, made.first, made.last, made.repeats)})
    return table('songs', {'number': 'u8', 'name': 'text', **module_songs.COLUMNS}, rows, source(schema(), "the songs and waves of folder 9 of the owner's disc, played by the game's own sound program on a bench with the chip's echo; " + module_songs.SAYS))


class Module:
    """What the reference rules ask of `ff9_tables.Tables`, answered from the tables of a module."""
    def __init__(self, made, book=None): self.schema = book or schema(); self.tables = self.schema['tables']; self.made = made

    def bytes(self, name):
        """The program's table, byte for byte but for the places of names and help lines, which no rule reads."""
        if name == 'base': return b''.join(bytes(r[n] for n in ('speed', 'strength', 'magic', 'spirit', 'stones', 'unknown5')) for r in self.made['characters']['rows'])
        t = self.tables[name]; out = bytearray()
        for row in self.made[name]['rows']:
            b = bytearray(t['record'])
            for f in t['fields']:
                if f.get('text'): continue
                form, many = Q.form(f['type']); v = row[f['name']]; struct.pack_into('<%d%s' % (many or 1, form), b, f['at'], *(v if many else [v]))
            out += b
        return bytes(out)

    def rows(self, name): t = self.tables[name]; b = self.bytes(name); return [Q.values([f for f in t['fields'] if not f.get('text')], b[i:i + t['record']]) for i in range(0, len(b), t['record'])]


# -- the look, painted by the game -----------------------------------------------------------------------------------------------------------------------
class Painter:
    """The menus' own drawing routines on the bench, with the pictures of 1/10010 in the picture memory."""
    G, ORDER, LIST, BOX = 0x80140000, 0x80150000, 0x80160000, 0x80170000

    def __init__(self, disc):
        import psx_gpu
        import r3000
        self.b = disc.program(); m = self.m = r3000.Machine(); m.load(0x80010000, self.b); m.r[28] = 0x80070514; self.g = psx_gpu.Gpu(); pictures = disc.archive(1, 10010).of(4)
        for b in pictures.values():
            at = 8
            for _ in range(1 + bool(b[4] & 8)): n, x, y, w, h = struct.unpack_from('<I4H', b, at); self.g.put(x, y, w, h, b[at + 12:at + 12 + 2 * w * h]); at += n
        self.inks = struct.unpack_from('<256H', pictures[0], 20)                                                                   # the letters' sixteen lists of colours
        m._put(0x8006794C, 4, self.G); m._put(0x8007716C, 4, self.ORDER); m._put(self.BOX + 16, 4, 0)

    def _paint(self, routine, *args, ground=0xFF00FF):
        m, g = self.m, self.g; [m._put(self.ORDER + 4 * i, 4, 0xFFFFFF) for i in range(32)]; m._put(0x80077170, 4, self.LIST); g.fill(0, 0, 320, 240, ground); g.send([0xE3000000, 0xE4000000 | 511 << 10 | 1023, 0xE5000000]); m.call(routine, *args)
        for layer in reversed(range(32)):
            at = m._get(self.ORDER + 4 * layer, 4) & 0xFFFFFF
            while at != 0xFFFFFF: head = m._get(0x80000000 | at, 4); g.send([m._get((0x80000000 | at) + 4 + 4 * i, 4) for i in range(head >> 24)]); at = head & 0xFFFFFF

    def dots(self, x, y, w, h): v = struct.unpack('<%dH' % (w * h), self.g.get(x, y, w, h)); return [[V._rgb(c) for c in v[w * j:w * j + w]] for j in range(h)]

    def sprite(self, number):
        """(wide, high, RGBA) of a small picture, by its number in the program's list (800275DC); what the ground shines through is clear."""
        w, h = self.b[SPRITES - 0x80010000 + 8 * number + 4:][:2]; seen = []
        for ground in (0xFF00FF, 0x00FF00): self._paint(0x800275DC, 8, 8, 5, number, ground=ground); seen.append(self.dots(8, 8, w, h))
        return w, h, b''.join(bytes((*a, 255)) if a == b else bytes(4) for p, q in zip(*seen) for a, b in zip(p, q))

    def window(self, w, h, colour):
        """The dots of a framed window (style 2 of 8002CD4C) of the grey (0) or the blue (1) setting, on two grounds."""
        out = []
        for ground in (0xFF00FF, 0x00FF00): self.m.write(self.BOX, struct.pack('<4h', 8, 8, w, h)); self._paint(0x8002CD4C, self.BOX, 5, 2, colour, ground=ground); out.append(self.dots(8, 8, w, h))
        return out

    def ink(self, letters, colour): return list(V._rgb(self.inks[16 * letters + colour]))


def look(disc, book):
    """(the table `look`, {name: (wide, high, RGBA)}): the frame, the filling and the hand, as the game paints them [HIGH: painted by its own routines]; which of the letters' colours stand for headings and
    for words that are less important is the recipe's choice [MEDIUM]."""
    p = Painter(disc); n, tile, inset = book['corner'], book['tile'], book['inset']; side = 2 * n + 1; icons = {book['hand']: p.sprite(HAND)}; rows = []
    for colour, name in enumerate(book['names']):
        wide, high = 2 * n + 3 * tile, 2 * n + 2 * tile; a, b = p.window(wide, high, colour); at = inset + tile
        fill = [[a[at + y][at + x] for x in range(tile)] for y in range(tile)]; inside = lambda x, y: inset <= x < wide - inset and inset <= y < high - inset
        if any(a[y][x] != fill[(y - inset) % tile][(x - inset) % tile] for y in range(n, high - n) for x in range(n, wide - n)): raise ValueError('the filling does not repeat every %d dots' % tile)
        def dot(x, y):
            """A dot of the frame's picture: clear outside, and where only the filling is seen."""
            sx, sy = x if x <= n else wide - side + x, y if y <= n else high - side + y
            if a[sy][sx] != b[sy][sx]: return bytes(4)
            return bytes(4) if inside(sx, sy) and a[sy][sx] == fill[(sy - inset) % tile][(sx - inset) % tile] else bytes((*a[sy][sx], 255))
        frame, filling = ('window', 'window-fill') if not colour else ('window-%d' % colour, 'window-fill-%d' % colour)
        icons[frame] = side, side, b''.join(dot(x, y) for y in range(side) for x in range(side)); icons[filling] = tile, tile, b''.join(bytes((*c, 255)) for line in fill for c in line)
        middle = [sum(c[k] for line in fill for c in line) // tile ** 2 for k in range(3)]
        rows.append({'name': name, 'frame': frame, 'corner': n, 'inset': inset, 'corners': middle * 4, 'hand': book['hand'], **{k: p.ink(*book[k]) for k in ('ink', 'ink_heading', 'ink_dim', 'ink_shadow')}, 'fill': filling})
    return table('look', LOOK, rows, source(schema(), 'the menus\' own drawing routines and pictures (1/10010) of the owner\'s disc, by data/ff9_module_recipe.json')), icons


def menu_sounds(disc, book):
    """(the table `menu_sounds`, {name: WAV bytes}): the sounds the menus ask for by number (tools/ff9_use.py --sounds) [HIGH], played by the game's own sound program without the chip's echo."""
    import ff9_sound
    import spu
    d = ff9_sound.Driver(disc); heard = {book[e]: U.SOUNDS[e] for e in V.EVENTS}
    return V._menu_sounds([(e, book[e]) for e in V.EVENTS], source(schema(), 'the sounds and waves of 1/10010 of the owner\'s disc, played by the game\'s own sound program')), {name: spu.wav(d.effect(n)) for name, n in heard.items()}


# -- made up ---------------------------------------------------------------------------------------------------------------------------------------------
def made_up_look():
    """A look of no game with a filling: the frame and pointer of VII's example, a chequered square, and a second row to choose."""
    t, icons = V.made_up_look(); four = lambda a, b: (4, 4, b''.join(bytes((*(a if (x ^ y) & 2 else b), 255)) for y in range(4) for x in range(4))); icons.update({'fill': four((60, 70, 60), (70, 84, 70)), 'fill-2': four((50, 50, 90), (60, 60, 108))})
    first = dict(t['rows'][0], fill='fill'); return dict(t, columns=LOOK, rows=[first, dict(first, name='Example look 2', fill='fill-2')]), icons


def made_up(seed=1):
    """Tables of the same names, columns and lengths with numbers of no game, shaped so that the rules have something to do."""
    r = random.Random(seed); s = schema(); src = {'game': 'example', 'edition': 'made up for this page', 'from': 'made up by tools/ff9_module_tables.py --made-up %d' % seed}; out = {}
    for name in TABLES:
        rows = []
        for i in range(s['tables'][name]['count']):
            row = {}
            for n, k in columns(s, name).items():
                many = next((Q.form(f['type'])[1] for f in s['tables'][name]['fields'] if f['name'] == n), 0); one = lambda: r.randrange(1 << 8 if k.endswith('8') else 1 << 15)
                row[n] = '' if k == 'text' else [one() for _ in range(many)] if many else one()
            rows.append(row)
        out[name] = table(name, columns(s, name), rows, src)
    rows = lambda name: out[name]['rows']; named = {'items': 'thing', 'support': 'knack', 'actions': 'deed', 'commands': 'order', 'key_items': 'keepsake'}
    for name, word in named.items(): [row.update(name='Made-up %s %d' % (word, i), help='Of no game.') for i, row in enumerate(rows(name))]
    hp = mp = need = 0
    for i in range(99): hp += r.randrange(5, 60); mp += r.randrange(1, 9); rows('levels')[i].update(hp=200 + hp, mp=150 + mp); rows('experience')[i]['experience'] = need; need += r.randrange(10, 400) * (i + 1)
    for i, row in enumerate(rows('support')): row.update(kind=r.randrange(4), stones=r.randrange(1, 13))
    for b in rows('bonuses'): b.update({n: r.choice([0, 0, 1, 2, 3]) for n in R.KEPT}, **{n: r.choice([0, 0, 0, 1 << r.randrange(8), r.randrange(256)]) for n in ('cancels', 'absorbs', 'half', 'weak', 'attack_up')})
    for d in rows('defences'): d.update({n: r.choice([0, r.randrange(1, 40)]) for n in d})
    lists = [r.sample(range(1, 256), 48) if n < 8 else [*r.sample(range(1, 256), 12), *[0] * 36] for n in range(16)]
    for i, row in enumerate(rows('ability_points')): a = lists[i // 48][i % 48]; row.update(ability=a, points=0 if i // 48 >= 8 or not a else r.randrange(5, 121))
    for i, it in enumerate(rows('items')):
        place = 0 if i < 88 else r.choice([1, 2, 3]) if i < 192 else 4; taught = [r.choice(lists[r.randrange(8)]) for _ in range(3)]
        it.update(worn_by=r.randrange(1, 4096) if i < 236 else 0, bonus=r.randrange(len(rows('bonuses'))), teaches=[a if r.random() < .8 else 0 for a in taught], kind=U.PLACES[place] if i < 224 else 8 if i < 236 else 5 if i < 252 else 4)
    rows('items')[255].update(name='', help='', kind=0)
    for w in rows('weapons'): w.update(statuses=r.randrange(64), element=r.choice([0, 0, 1 << r.randrange(8)]))
    e = random.Random(seed + 92)                                                                         # what battles go by, with chance of its own: weapons that strike, and nothing that ends or prevents a fall
    for w in rows('weapons'): w.update(rule=e.choice([1, 1, 2, 3, 4]), power=e.randrange(8, 60), rate=e.randrange(5, 40), marks=e.choice([5, 7, 10, 24]))
    for i, q in enumerate(rows('statuses')): q.update(every=e.randrange(5, 40), lasts=e.randrange(20, 400), ends=e.randrange(1 << 16) & ~(0x100 | 1 << i) if i in (0, 8, 14) else 1 << e.randrange(9, 32) & ~(1 << i), prevents=0xFFFFFFFF if i == 0 else 1 << e.randrange(10, 32))
    for i, e in enumerate(rows('effects')): e.update(rule=(69, 70, 71, 72, 73, 62, 76)[i % 7], power=r.randrange(1, 60), aim=0x30 | (0x121 if i == 27 else r.randrange(1, 0x100)) << 8, statuses=r.randrange(1 << 16))
    for i, a in enumerate(rows('actions')):
        a.update(rule=r.choice([10, 10, 13, 12]), power=r.randrange(1, 60), aim=r.choice([0, 3, 4, 8]) | r.randrange(0x200) << 8, statuses=r.randrange(8), mp=r.randrange(1, 30), use=r.choice([0, 1, 1, 5, 4]))
    for i, c in enumerate(rows('commands')): c.update(kind=1 if i >= 20 else 0, many=r.randrange(2, 9) if i >= 20 else 0, first=(i - 20) * 6 if i >= 20 else i)
    for i in range(16): rows('actions')[i]['mp'] = 0                                                      # what the commands that stand for one action do: a blow costs nothing
    for i, c in enumerate(rows('command_lists')): c['action'] = r.choice([a for a in lists[r.randrange(8)] if a < 192])
    for i, c in enumerate(rows('command_sets')): c['commands'] = [r.randrange(8, 20), r.randrange(20, 48)]
    for i in range(8):                                                                                   # the first eight have a command whose list is of what they learn themselves
        own = [a for a in lists[i] if a < 192]; rows('command_sets')[i]['commands'][1] = 20 + i
        for k in range(rows('commands')[20 + i]['many']): rows('command_lists')[i * 6 + k]['action'] = own[(5 * k + i) % len(own)]
    out['characters'] = table('characters', CHARACTERS, [{'name': 'Made-up character %d' % i, 'speed': r.randrange(8, 25), 'strength': r.randrange(10, 26), 'magic': r.randrange(10, 26), 'spirit': r.randrange(10, 26), 'stones': r.randrange(5, 20), 'unknown5': 0, 'worn_by': 0x800 >> i, 'learns': int(i < 8)} for i in range(12)], src)
    worn = lambda i, p: r.choice([k for k in range(224) if rows('items')[k]['kind'] & U.PLACES[p] and rows('items')[k]['worn_by'] & 0x800 >> i] or [255])
    out['starting_characters'] = table('starting_characters', STARTING, [{'set': s_, 'kind': 5 if i < 8 else 0x15, 'level': r.randrange(1, 9), 'worn': [worn(i, p) if p == 0 or r.random() < .7 else 255 for p in range(5)], 'average': int(i == 6), 'row': int(i % 3 != 1)} for i, s_ in enumerate(SETS)], src)
    out.update(neutral(out, src, 1234, 1)); out['starting_bag']['rows'] = [{'slot': 0, 'number': 236, 'count': 3}, {'slot': 1, 'number': 3, 'count': 1}, {'slot': 3, 'number': 240, 'count': 2}]
    q = random.Random(seed + 60)                                                                         # shops: a few things each, one with all 32 and no end, one empty; what is made takes two things, sometimes the same twice, once only one
    for i, row in enumerate(rows('shops')): many = 32 if i == 9 else 0 if i == 23 else q.randrange(2, 12); row['sells'] = ([*q.sample(range(255), many), 255, *[0] * 32])[:32]
    for i, row in enumerate(rows('synthesis')): a, b, c = q.sample(range(255), 3); row.update({'price': q.randrange(1, 9000), 'from': [a, a if i % 7 == 1 else 255 if i == 5 else b], 'makes': c, 'shops': q.randrange(1, 128)})
    for row in rows('items'): row['price'] = q.choice([1, 2, 5]) * q.randrange(1, 400)
    rows('items')[7]['price'] = 0; out['shop_names'] = shop_names({i: {'name': 'Made-up %s' % ('shop' if i < 32 else 'smithy'), 'place': 'Nowhere, number %d' % i} for i in range(SHOPS) if i not in (23, 39)}, src)
    out.update({n: table(n, B.PLAN[n][0], rows, src) for n, rows in B.made_up(random.Random(seed + 90)).items()})
    out['maps'] = table('maps', {'map': 'text', 'title': 'text'}, [{'map': 'room', 'title': ''}], src)     # the example's only map
    out['encounters'] = table('encounters', ff9_encounters.COLUMNS, ff9_encounters.made_up_rows(random.Random(seed + 91), 1, 3), src)
    out['look'] = made_up_look()[0]; out['menu_sounds'] = dict(V.made_up_sounds()[0], source=src); return out


def made_up_sounds(): return V.made_up_sounds()


# written as VII's are: FFOracle's builder asks each game's writer for these by name
write, write_icons, write_sounds = V.write, V.write_icons, V.write_sounds


def plan(s=None):
    s = s or schema(); lines = ['%s, %s: %d tables of the programs as tables of the module' % (GAME, s['edition'], len(TABLES))]; show = lambda cols: ', '.join('%s %s' % kv for kv in cols.items())
    for name, reader in TABLES.items(): lines.append('  %-16s %3d rows  %s (read by %s)\n      %s' % (name, s['tables'][name]['count'], s['tables'][name]['label'], reader, show(columns(s, name))))
    lines.append('and those put together from several places:')
    for name, cols, label in (('characters', CHARACTERS, '12 rows: names, base values and marks of who can come along (ff9-levels, ff9-equipment, ff9-abilities)'), ('starting_characters', STARTING, '12 rows: how each joins (all ff9 providers)'), ('new_game', NEW_GAME, '1 row (ff9-abilities, ff9-shops)'),
                              ('shop_names', SHOP_NAMES, '40 rows: what each shop is and where (ff9-shops)'), ('bag', V.NEUTRAL['bag'][0], 'the bag (items)'), ('starting_bag', V.NEUTRAL['starting_bag'][0], 'empty: a new game has nothing in the bag (items)'), ('look', LOOK, 'the grey and the blue windows (ff9-look)'), ('menu_sounds', V.NEUTRAL['menu_sounds'][0], 'the menus\' sounds (ff9-look)')):
        lines.append('  %-19s %s\n      %s' % (name, label, show(cols)))
    return '\n'.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0]); p.add_argument('disc', nargs='?', help='a disc image of Final Fantasy IX (USA)'); p.add_argument('--plan', action='store_true', help='print the tables and their columns')
    p.add_argument('--out', help='the folder of the module: tables are written into FOLDER/tables, pictures into icons/, sounds into sounds/'); p.add_argument('--made-up', type=int, metavar='SEED', help='numbers of no game instead of a disc'); a = p.parse_args()
    if a.plan: print(plan()); return 0
    if (not a.disc and a.made_up is None) or not a.out: p.error('a disc (or --made-up SEED) and --out are needed, or --plan')
    if a.made_up is not None: made, icons, sounds = made_up(a.made_up), made_up_look()[1], V.made_up_sounds()[1]
    else:
        disc = X.Disc(a.disc); made = tables(disc); book = V.F.data('data/ff9_module_recipe.json'); made['look'], icons = look(disc, book['look']); made['menu_sounds'], sounds = menu_sounds(disc, book['menu_sounds'])
    listed = V.write(a.out, made); V.write_icons(a.out, icons); V.write_sounds(a.out, sounds)
    for name, t in made.items(): print('%-20s %3d rows, %2d columns -> %s' % (name, len(t['rows']), len(t['columns']), listed[name]))
    print('for module.json: "sources": %s' % json.dumps({'game': GAME, 'edition': made['items']['source']['edition']})); return 0


if __name__ == '__main__': sys.exit(main())
