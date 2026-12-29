#!/usr/bin/env python3
"""The Pixel Remasters beside the first versions of the same games: which monster, item, spell, job, battle, map and song is which, what stayed and what changed. Page: docs/games/pr-concord.md.

  python3 -B tools/pr_concord.py --summary                                            how many of each kind have a partner (no game needed)
  python3 -B tools/pr_concord.py --of 4 monsters 17                                   old number to new; --back: new to old. Maps: --of 4 maps 23, --of 4 maps Map_20011_3 --back
  python3 -B tools/pr_concord.py GAME_FOLDER --older ANALYSIS_FOLDER --check          every pair measured again from the files of both
  python3 -B tools/pr_concord.py GAME_FOLDER --older ANALYSIS_FOLDER --changed monsters   what is different, row by row; --later: beside the later version that the numbers come from (FF1 to FF4)
  python3 -B tools/pr_concord.py GAME_FOLDER --older ANALYSIS_FOLDER --chests         the chests of paired maps: same content, another one, gone, new
  python3 -B tools/pr_concord.py GAME_FOLDER --older ANALYSIS_FOLDER --left --taught  what monsters leave and what can be stolen; what is learned (FF4 to FF6), and at what price
  python3 -B tools/pr_concord.py GAME_FOLDER --older ANALYSIS_FOLDER --line E0008_00_155_a_10    a line of the Pixel Remaster and the old message it comes from

GAME_FOLDER is a Pixel Remaster (Steam or Android), ANALYSIS_FOLDER the folder with ff1/nes, ff4/snes and so on; the first Japanese version of each game leads.
The pairs are in data/pr_concord.json: numbers and names of files only. Standard library only, read-only."""
import argparse, collections, functools, json, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_game  # noqa: E402

FIRST = {1: 'ff1/nes/Final Fantasy (Japan) (Rev 0A).nes', 2: 'ff2/nes/Final Fantasy II (Japan).nes', 3: 'ff3/nes/Final Fantasy III (Japan).nes', 4: 'ff4/snes/Final Fantasy IV (Japan).sfc', 5: 'ff5/snes/Final Fantasy V (Japan).sfc', 6: 'ff6/snes/Final Fantasy VI (Japan).sfc'}


class Old1:
    """FINAL FANTASY, Famicom."""
    def __init__(self, path): import ff1_nes; self.r = ff1_nes.Rom(path)

    def monsters(self): return {i: (self.r.named('monsters', i), self.r.row('monsters', i)) for i in range(128)}

    def items(self):
        out = {i: (self.r.said('names', i), {'price': self.r.price(i)}) for i in range(1, 0x6C) if self.r.said('names', i)}
        for t, a in (('weapons', 0x1C), ('armour', 0x44)):
            for i in range(40): out[a + i][1].update(self.r.row(t, i))
        return out

    def spells(self): return {i: (self.r.said('names', 0xB0 + i) if i < 64 else '', {**self.r.row('spells', i), **({'price': self.r.price(0xB0 + i)} if i < 64 else {})}) for i in range(92)}

    def fights(self): return {i: self.r.formation(i) for i in range(128)}                                          # [(monster, fewest, most)]

    def fight(self, i): return self.r.formation(i)

    def meeting(self, q): v = self.r.row('encounters', q); return [(v['formation_%d' % k], c / 64) for k, c in enumerate((12, 12, 12, 12, 6, 6, 3, 1))]      # [(fight, chance)] of a row: 0 to 63 parts of the world, then the maps

    def area(self, i): return 64 + i if self.r.row('rates', i + 1)['below'] else None                              # the row of a map where a step can start a battle

    def worlds(self): import ff1_nes_media; return {0: ff1_nes_media.World(self.r).rows()}

    def characters(self): return {i: ('', self.r.row('classes', i)) for i in range(6)}

    def shops(self):
        """{shop: [item, or 1000 + spell]}"""
        return {i: [v - 0xB0 + 1000 if v >= 0xB0 else v for v in goods] for i, (_kind, goods, _price) in ((i, self.r.shop(i)) for i in range(71)) if goods}

    def messages(self): return {k + i: self.r.text(t, i) for t, n, k in (('lines', 256, 0), ('story', 25, 256)) for i in range(n)}

    def songs(self): import ff1_nes_media; m = ff1_nes_media.Maps(self.r); return {i: self.r.b[0x3CFC5 + m.tiles(i)] & 0x3F for i in range(61)}    # by the set of squares (0F:CFC5)

    def maps(self):
        """{map: (layers, each rows of square numbers; chests [(x, y, item or None, gil)]; ways [(x, y, map or None, x there, y there)]; people [(x, y)])}"""
        import ff1_nes_media; m = next(c for c in vars(ff1_nes_media).values() if isinstance(c, type) and hasattr(c, 'squares'))(self.r); out = {}; T = self.r
        for i in range(61):
            marks = m.marks(i); out[i] = ([[list(r) for r in m.squares(i)]], [(x, y, *self.chest(n)) for x, y, k, n in marks if k == 'chest'], [(x, y, *(m.way(n)[:3] if k == 'way' else (None, 0, 0))) for x, y, k, n in marks if k in ('way', 'world', 'back')], [(p[1], p[2]) for p in m.people(i)])
        return out

    def chest(self, n): v = self.r.row('chests', n)['thing']; return (v, 0) if v < 0x6C else (None, self.r.price(v))


class Old2:
    """FINAL FANTASY II, Famicom."""
    def __init__(self, path): import ff2_nes; self.r = ff2_nes.Rom(path)

    def monsters(self): return {i: (self.r.said('monsters', i), self.r.monster(i)) for i in range(128)}

    def items(self):
        out = {i: (self.r.said('names', i), {'price': self.r.price(i)}) for i in range(1, 0xC0)}
        for t, a, n in (('weapons', 0x30, 64), ('armour', 0x6F, 41)):
            for i in range(n): out.setdefault(a + i, (self.r.said('names', a + i), {}))[1].update(self.r.row(t, i))
        return out

    def spells(self): return {i: (self.r.said('attacks', i), self.r.row('spells', i)) for i in range(70)}

    def fights(self): return {i: self.r.formation(i) for i in range(128)}

    def fight(self, i): return self.r.formation(i & 0x7F, i > 0x7F)                                                # bit 7 takes the second row of numbers

    def meeting(self, q): v = self.r.row('groups', q); return [(v['formation_%d' % k], c / 64) for k, c in enumerate((12, 12, 12, 12, 6, 6, 3, 1))]

    def area(self, i): return self.r.row('map_group', i)['group'] if self.r.row('map_chance', i)['below'] else None

    def worlds(self): return {0: [self.r.world_row(y)[0] for y in range(256)]}

    def characters(self): return {i: ('', self.r.party(i)) for i in range(9)}

    def shops(self): return {i: [v['thing_%d' % k] for k in range(4) if v['thing_%d' % k]] for i, v in ((i, self.r.row('shops', i)) for i in range(28))}

    def messages(self): return {k + i: self.r.text(t, i) for t, n, k in (('lines', 256, 0), ('more', 256, 256), ('scenes', 81, 512), ('menus', 78, 593)) for i in range(n)}

    def scenes(self):
        """{scene, or 1000 + kind of person: [messages it shows, numbers as in messages()]}"""
        import ff2_nes_scenes; S = ff2_nes_scenes.Scenes(self.r); out = {i: [512 + c[1] for _at, c in S.steps(i)[0] if c[0] == 0xF0] for i in range(ff2_nes_scenes.COUNT)}
        at = [self.r.person(k) for k in range(193)]; ends = sorted({self._row(k) for k in range(193)}); size = dict(zip(ends, [b - a for a, b in zip(ends, ends[1:])] + [24]))      # a row ends where the next begins
        return {**out, **{1000 + k: [v + 256 * (t == 'more') for v in row[:size[self._row(k)]]] for k, (t, row) in enumerate(at)}}

    def _row(self, kind): at = int(self.r.person.__globals__['BOOK']['people']['at'], 16); return self.r.b[at + 2 * kind] | self.r.b[at + 2 * kind + 1] << 8

    def songs(self): return {i: self.r.b[0x2000 + 16 * i + 15] & 0x3F for i in range(256)}                         # byte 15 of a map's 16 (0F:D0C9)

    def maps(self):
        import ff2_nes_media; m = ff2_nes_media.Maps(self.r); out = {}
        for i in range(256):
            marks = m.marks(i); out[i] = ([[list(r) for r in m.squares(i)]], [(x, y, *self.chest(n)) for x, y, k, n in marks if k == 'chest' and n], [(x, y, n, *m.entry(n)) for x, y, k, n in marks if k in ('way', 'door') and n] + [(x, y, None, 0, 0) for x, y, _k in m.leaves(i)], [])
        return out

    def chest(self, n): return (None, self.r.price(n)) if 0xD0 <= n < 0xE0 else (self.r.b[0x0C00 + n], 0)              # D0 to DF hold gil: the price list at their number (0F:EFAD)


class Old3:
    """FINAL FANTASY III, Famicom."""
    def __init__(self, path): import ff3_nes; self.r = ff3_nes.Rom(path)

    def monsters(self): n = self.r.names('monsters'); return {i: (n[i], {**self.r.monster(i), **self.r.row('gil', i), **self.r.row('exp', self.r.row('exp_rows', i)['row'])}) for i in range(len(n)) if n[i]}

    def items(self):
        n = self.r.names('items'); out = {i: (n[i], {'price': self.r.row('prices', i)['gil']}) for i in range(1, 256) if n[i]}
        for i in range(self.r.count('equipment')):
            if i in out: out[i][1].update(self.r.row('equipment', i))
        return out

    def spells(self): return {i: (self.r.spell_name(i), self.r.row('spells', i)) for i in range(self.r.count('spells'))}

    def jobs(self): n = self.r.names('jobs'); return {i: (n[i], self.r.row('jobs', i)) for i in range(22)}

    def fights(self):
        out = {}
        for i in range(512): f = self.r.row('formations', i); out[i] = [(m, n >> 4, n & 15) for m, n in zip(self.r.row('groups', f['group'])['monsters'], self.r.row('numbers', f['numbers'] & 63)['of_each']) if m != 255 and n]
        return out

    def meeting(self, q): return [(f + (q & 256), c / 64) for f, c in zip(self.r.row('encounters', q & 255)['formations'], (12, 12, 12, 12, 6, 6, 3, 1))]      # from 256 on: the same row for the maps of the second half

    def area(self, i): return self.r.row('map_rows', i)['encounters'] + (i & 256) if self.r.row('map_rates', i)['of_256'] else None

    def worlds(self): import ff3_nes_media; m = ff3_nes_media.Maps(self.r); return {w: [m.world_row(w, y)[0][:128 if w < 2 else 256] for y in range(128 if w < 2 else 256)] for w in range(5)}

    def shops(self):
        """By the person who keeps it, 256 more in the second group of maps."""
        import ff3_nes; people = next(c for c in vars(ff3_nes).values() if isinstance(c, type) and hasattr(c, 'shop'))(self.r); return {256 * g + w: v[1] for g in (0, 1) for w in range(0xE3, 0xFC) for v in [people.shop(g, w)] if v and v[1]}

    def messages(self): return {i: self.r.said(i) for i in range(1024)}

    def scenes(self): import ff3_nes; S = ff3_nes.Scripts(self.r); return {**{i: [n for c, n in S.scene(i)[0] or () if c == 0xF1] for i in range(256)}, **{1000 + 256 * q + w: [v + (768 if q else 512) for v in (S.person(q, w) or ((), ()))[1]] for q in (0, 1) for w in range(0xE0)}}      # from 1000 on the people, 256 more in the second group

    def songs(self): import ff3_nes_media; m = ff3_nes_media.Maps(self.r); return {i: m.header(i >> 8, i & 255)['song'] for i in range(512)}

    def maps(self):
        """Maps by group times 256 plus number."""
        import ff3_nes_media; m = ff3_nes_media.Maps(self.r); out = {}
        for i in range(512):
            v = m.layout(m.layout_number(i >> 8, i & 255))[0]; marks = m.marks(i >> 8, i & 255); out[i] = ([[list(v[32 * y:32 * y + 32]) for y in range(32)]], [(x, y, v if k == 'item' else None, v if k == 'gil' else 0) for x, y, _w, _n, k, v, _b in m.holds(i >> 8, i & 255)],
                [(x, y, *((i & 256 | n, m.header(i >> 8, n)['x'], m.header(i >> 8, n)['y']) if n is not None else (None, 0, 0))) for x, y, _s, k, n in marks if 'door' in k or k in ('way', 'world', 'back')], [(p[1] & 31, p[2] & 31) for p in m.people(i >> 8, i & 255)])
        return out


class Old4:
    """FINAL FANTASY IV, Super Famicom."""
    def __init__(self, path): import ff4_rom; self.path = path; self.r = ff4_rom.Rom(path)

    def monsters(self): n = self.r.names('monsters', True); return {i: (n[i], self.r.monster(i)) for i in range(224)}

    def items(self):
        n = self.r.names('items', True); out = {i: (n[i], {'price': self.r.price(i)}) for i in range(1, 256) if n[i]}
        for t, a in (('weapons', 0), ('armour', self.r.table('weapons')[2])):
            for i in range(self.r.table(t)[2]):
                if a + i in out: out[a + i][1].update(self.r.fields(t, i))
        return out

    def spells(self): n = self.r.names('spells', True); return {i: (n[i], self.r.fields('spells', i) if i < self.r.table('spells')[2] else {}) for i in range(len(n)) if n[i]}

    def fights(self):
        out = {}
        for i in range(self.r.table('formations')[2]): f = self.r.fields('formations', i); out[i] = [(f['monster_' + k], f['counts'] >> s & 3, f['counts'] >> s & 3) for k, s in (('a', 6), ('b', 4), ('c', 2)) if f['monster_' + k] != 255 and f['counts'] >> s & 3]
        return out

    def meeting(self, q): v = self.r.fields('encounter_groups_world' if q > 999 else 'encounter_groups', q % 1000 // 2); return [(v['formation_%d' % k] + 256 * (q & 1), c / 256) for k, c in enumerate((43, 43, 43, 43, 32, 32, 16, 4))]

    def area(self, i): return 2 * self.r.fields('encounter_group_maps', i)['group'] + (i > 255) if self.r.fields('encounter_rate_maps', i)['rate'] else None      # twice the group, 1 more in the second half of the maps; the world's groups from 1000

    def worlds(self): import ff4_snes_media; m = ff4_snes_media.Media(self.path); return {w: [r[:128 if w == 1 else 256] for r in m.world(w)[2]][:128 if w == 1 else 256] for w in range(3)}

    def characters(self): return {i: ('', self.r.fields('members', i)) for i in range(14)}

    def shops(self): return {i: q for i in range(self.r.table('shops')[2]) for q in [[v for v in self.r.fields('shops', i).values() if v != 255]] if len(q) > 1}      # rows of one or none are no shops

    def messages(self): import ff4_events; return dict(enumerate(ff4_events.lead_messages(self.r)[0]))             # the one row of numbers of data/ff4_concord.json

    def scenes(self): import ff4_events; return {i: sorted(v) for i, v in ff4_events.events(self.r, ff4_events.lead_messages(self.r)[1]).items()}

    def scene_fights(self): import ff4_events; return {i: {f + k for f in v['battle'] for k in (0, 256)} for i, v in ff4_events.deeds(self.r).items()}      # the byte in the script names one of two halves

    def songs(self): return {i: self.r.map_info(i)['song'] for i in range(383)}

    def maps(self):
        r = self.r; out = {}
        for i in range(383):
            v = r.layout(r.map_info(i)['layout'] + (256 if i > 255 else 0))[0]; q = r.points(i); out[i] = ([[list(v[32 * y:32 * y + 32]) for y in range(32)]], [(p['x'], p['y'], p.get('item'), p.get('gil', 0)) for p in q if p['kind'] == 'treasure'], [(p['x'], p['y'], p.get('map'), p['to_x'], p['to_y']) for p in q if p['kind'] == 'door'], [(p['x'], p['y']) for p in r.people(i)])
        return out


class Snes:
    """What the readers of FF5 and FF6 share: rows by the fields of their schemas."""

    def row(self, name, i):
        raw = self.r.row(name, i); out = {}
        for f in self.r.schema['tables'][name]['fields']:
            n = f.get('count', 1); w = f['width'] // n; v = [int.from_bytes(bytes(raw[f['at'] + w * k:f['at'] + w * (k + 1)]), 'little') & f.get('mask', -1) for k in range(n)]; out[f['key']] = v if n > 1 else v[0]
        return out


class Old5(Snes):
    """FINAL FANTASY V, Super Famicom."""
    def __init__(self, path): import ff5_rom; self.path = path; self.r = ff5_rom.Rom(path)

    def price(self, table, i): p = self.row(table, i); return p['digits'] * 10 ** (p['exponent'] & 7)

    def monsters(self): return {i: (self.r.monster_name(i), {**self.row('monsters', i), **self.row('steal_drop', i)}) for i in range(384) if self.r.monster_name(i)}

    def items(self):
        n = self.r.names('items'); out = {i: (n[i], {'price': self.price('item_prices', i)}) for i in range(256) if n[i]}
        for t, at in (('weapons', 0), ('armour', 128), ('consumables', 224)):
            for i in range(self.r.schema['tables'][t]['count']):
                if at + i in out: out[at + i][1].update(self.row(t, i))
        return out

    def spells(self): n = self.r.names('spells'); return {i: (n[i], self.row('magic', i)) for i in range(min(256, len(n))) if n[i]}

    def jobs(self): n = self.r.names('jobs'); return {i: (n[i], self.row('job_stats', i)) for i in range(22)}

    def fights(self): return {i: [(m, 1, 1) for m in self.row('formations', i)['enemies'] if m != 255] for i in range(512)}

    def meeting(self, q): v = self.row('encounter_groups', q); return [(v['formation_%d' % (k + 1)], c / 256) for k, c in enumerate((90, 90, 60, 16))]

    def area(self, i): return int.from_bytes(bytes(self.r.row('map_groups', i)), 'little')

    def worlds(self): import ff5_snes_media; m = ff5_snes_media.Media(self.path); return {w: [(lambda v: v[0] if isinstance(v, tuple) else v)(m.world_row(w, y)) for y in range(256)] for w in range(5)}

    def shops(self): return {i: q for i in range(64) for v in [self.row('shops', i)] for q in [[x + 1000 * (v['kind'] & 7 == 0) for x in v['goods'] if x]] if q}

    def messages(self): return {i: self.r.dialogue(0xA0000 + int.from_bytes(bytes(self.r.row('text_pointers', i)), 'little'))[0] for i in range(2176)}

    def scenes(self):
        import ff5_script, ff5_snes_media; S = ff5_script.Script(ff5_snes_media.Media(self.path)); S.said = lambda *_: ''; S.battle = S.place = lambda *_: ''      # the numbers are enough
        return {i: [v for *_, links in S.event(i) for k, v in links if k == 'dialogue'] for i in range(1940)}

    def scene_fights(self):
        """{event: {fights it may start}}"""
        import ff5_script, ff5_snes_media; S = ff5_script.Script(ff5_snes_media.Media(self.path)); S.said = S.battle = S.place = lambda *_: ''
        return {i: {v for *_, links in S.event(i) for k, q in links if k == 'event_battles' for raw in [bytes(self.r.row('event_battles', q))] for v in struct.unpack('<2H', raw[:4])} for i in range(1940)}

    def songs(self): import ff5_snes_media; r = ff5_snes_media.Media(self.path); return {i: r.header(i)[25] for i in range(512)}

    def maps(self):
        import ff5_script, ff5_snes_media; r = ff5_snes_media.Media(self.path); S = next(c for c in vars(ff5_script).values() if isinstance(c, type) and hasattr(c, 'treasure'))(r); out = {}
        for i in range(512):
            h = r.header(i); v = int.from_bytes(h[12:16], 'little'); w = S.objects(i)
            out[i] = ([[list(t[64 * y:64 * y + 64]) for y in range(64)] for t in (r.layer((v >> 10 * k & 0x3FF) - 1) for k in (0, 1))], [(c['x'], c['y'], c['id'] if c['what'] == 'items' else 1000 + c['id'] if c['what'] == 'magic' else None, c['id'] if c['what'] == 'gil' else 0) for c in w['chests']], [(e['x'], e['y'], e['map'], e['to_x'], e['to_y']) for e in w['exits']], [(p['x'], p['y']) for p in w['people']])
        return out


class Old6(Snes):
    """FINAL FANTASY VI, Super Famicom."""
    def __init__(self, path): import ff6_rom; self.path = path; self.r = ff6_rom.Rom(path)

    def monsters(self): n = self.r.names('monsters'); return {i: (n[i], {**self.row('monsters', i), **self.row('steal_drop', i)}) for i in range(384) if n[i]}

    def items(self): n = self.r.names('items'); return {i: (n[i], self.row('items', i)) for i in range(256) if n[i]}

    def spells(self): n = self.r.names('magic'); return {i: (n[i], self.row('magic', i)) for i in range(256) if n[i]}

    def espers(self): n = self.r.names('espers'); return {i: (n[i], self.row('espers', i)) for i in range(27)}

    def fights(self):
        out = {}
        for i in range(576): f = self.row('formations', i); out[i] = [(m + 256 * (f['high'] >> k & 1), 1, 1) for k, m in enumerate(f['monsters']) if m != 255]
        return out

    def meeting(self, q):
        out = []
        for k, c in enumerate((80, 80, 80, 16)): f = int.from_bytes(bytes(self.r.row('encounter_groups', q)[2 * k:2 * k + 2]), 'little'); out += [((f & 0x7FFF) + j, c / 1024) for j in range(4)] if f & 0x8000 else [(f, c / 256)]
        return out

    def area(self, i): return self.row('map_groups', i)['group'] if self._media.map_info(i)['encounters'] else None

    def worlds(self): return {w: (lambda n, t: [t[n * y:n * y + n] for y in range(n)])(*self._media.world(w)[:2]) for w in range(3)}

    def messages(self): return {i: self.r.dialogue(i) for i in range(3084)}

    def _read(self, wanted, value):
        """{place in the file where something on a map or the program begins an event (CA/0000 is A0000): what its commands ``wanted`` name, in the parts it calls or goes to too}"""
        import ff6_script; S = ff6_script.Script(self._media); part = {}; out = {}
        def read(p):
            if p not in part:
                try: rows = S.steps(p)
                except (ValueError, IndexError): rows = []
                part[p] = [v for _p, raw, mode in rows if mode == 'field' and raw[0] in wanted for v in value(raw)], [t for _p, raw, mode in rows if mode == 'field' for t in S.targets(raw, mode)]
            return part[p]
        for p, mode in S.entries():
            if mode != 'field': continue
            todo, seen, found = [(p, 0)], set(), []
            while todo:
                q, deep = todo.pop(0)
                if q in seen: continue
                seen.add(q); here, on = read(q); found += here; todo += [(t, deep + 1) for t in on if deep < 3]
            out[p] = found
        return out

    def scenes(self): return self._read((0x48, 0x4B), lambda raw: [(raw[1] | raw[2] << 8) & 0x1FFF])

    def scene_fights(self): return {i: set(v) for i, v in self._read((0x4C, 0x4D), lambda raw: [v & 0x7FFF for v in struct.unpack('<2H', bytes(self.r.row('event_battles', raw[1]))[:4])]).items()}

    @functools.cached_property
    def _media(self): import ff6_snes_media; return ff6_snes_media.Media(self.path)

    def characters(self): n = self.r.names('characters'); return {i: (n[i], self.row('characters', i)) for i in range(34)}

    def shops(self): return {i: q for i in range(128) for v in [self.row('shops', i)] for q in [[x for x in v['goods'] if x != 255]] if v['kind'] & 7 and len(q) > 1}

    def songs(self): return {i: self._media.map_info(i)['song'] for i in range(415)}

    def maps(self):
        import ff6_script, ff6_snes_media; r = ff6_snes_media.Media(self.path); S = next(c for c in vars(ff6_script).values() if isinstance(c, type) and hasattr(c, 'exits'))(r); out = {}
        for i in range(3, 415):
            h = r.map_info(i); L = []
            for k in (0, 1):
                w, tall = h['sizes'][k]; t = r.layer(h['tilemaps'][k])
                if len(t) >= w * tall: L.append([list(t[w * y:w * y + w]) for y in range(tall)])
            out[i] = (L, [(c['x'], c['y'], c['value'] if c['kind'] == 'item' else None, c['value'] if c['kind'] == 'gil' else 0) for c in S.chests(i)], [(e['x'], e['y'], e['map'], e['to_x'], e['to_y']) for e in S.exits(i)], [(p['x'], p['y']) for p in S.npcs(i)])
        return out


OLD = {1: Old1, 2: Old2, 3: Old3, 4: Old4, 5: Old5, 6: Old6}
ROMAN = ('', 'I', 'II', 'III', 'IV', 'V', 'VI')


class Remake3:
    """FINAL FANTASY III, Nintendo DS. Its numbers stand between the cartridge and the Pixel Remaster (data/ff3_editions.json); rows by the numbers of the Pixel Remaster."""
    PATH = 'ff3/nds/Final Fantasy III.nds'

    def __init__(self, path, new): import ff3_nds; self.g = ff3_nds.Game(path)

    def monsters(self): return {r['number']: ('', r) for r in self.g.table('monster_parameter')}

    def items(self):
        at = {r['number']: r for t in ('items', 'weapons', 'armour', 'magic', 'key_items') for r in self.g.table(t)}; own = pairs(3, 'items')
        with open(os.path.join(HERE, '..', 'data', 'ff3_editions.json'), encoding='utf-8') as f: to = json.load(f)['things']['to']
        return {own[i]: ('', at[v]) for i, v in enumerate(to) if v in at and i in own}

    def levels(self): return {i + 1: r['total_for_level'] for i, r in enumerate(self.g.table('exp'))}


class Dawn:
    """Dawn of Souls (Game Boy Advance, USA), FINAL FANTASY I and II; rows by the numbers of the Pixel Remaster. Items by their English names, which are the same in both."""
    PATH = 'ff1/gba/Final Fantasy I & II - Dawn of Souls (U).gba'

    def __init__(self, path, new): self.new, self.n = new, new.g.number; import ff1_gba, ff2_gba; self.r = (ff1_gba, ff2_gba)[self.n - 1].Rom(path)

    def monsters(self): return {i + 1: ('', self.r.row('monsters', i)) for i in range(128)}

    def items(self):
        plain = lambda s: re.sub(r'[^a-z0-9]', '', re.sub('<[^>]*>', '', s).lower()); free = collections.defaultdict(list); out = {}
        for i, (name, _) in self.new.items().items(): free[plain(name(lang='en'))].append(i)
        for t in ('weapons', 'armour', 'items')[:4 - self.n]:
            for i in range(self.r.count(t)):
                try: k = plain(self.r.named(t, i))
                except (IndexError, KeyError): continue
                if k and free[k]: out[free[k].pop(0)] = ('', {**self.r.row(t, i), 'table': t})
        return out

    def characters(self): return {i + 1: ('', self.r.row('start', i)) for i in range(6)}

    def levels(self): return {1: 0, **{i + 2: self.r.row('experience', i)['total'] for i in range(98)}}


class Advance4:
    """FINAL FANTASY IV Advance (Game Boy Advance, USA), which has the cartridge's numbers."""
    PATH = 'ff4/gba/Final Fantasy IV Advance (U).gba'

    def __init__(self, path, new): import ff4_gba; self.r = ff4_gba.Rom(path)

    def monsters(self): own = pairs(4, 'monsters'); return {own[i]: ('', self.r.row('monsters', i)) for i in own}


#: a later version whose numbers the Pixel Remaster took over
LATER = {1: ('GBA', Dawn), 2: ('GBA', Dawn), 3: ('DS', Remake3), 4: ('GBA', Advance4)}


class New:
    """A Pixel Remaster in the same form."""
    def __init__(self, g): self.g = g

    def _name(self, table, i, lang='ja'): return re.sub('<[^>]*>', '', self.g.title(table, i, lang))

    def monsters(self): return self._rows('monster')

    def spells(self): return self._rows('ability')

    def jobs(self): return self._rows('job')

    def items(self): T = {1: 'item', 2: 'weapon', 3: 'armor'}; return {i: (functools.partial(self._name, 'content', i), self.g.rows(T[c['type_id']]).get(c['type_value'], {})) for i, c in self.g.rows('content').items() if c['type_id'] in T}

    def _rows(self, table): return {i: (functools.partial(self._name, table, i), r) for i, r in self.g.rows(table).items()}

    def characters(self): return {i: (functools.partial(self.g.text, r['mes_id_name'] or ''), r) for i, r in self.g.rows('character_status').items()}

    def shops(self):
        out = collections.defaultdict(list)
        for r in self.g.rows('product').values(): out[r['group_id']].append(r['content_id'])
        return {i: v for i, v in out.items() if any(v)}

    def messages(self, lang='ja'): return {k: v for k, v in self.g.lists(lang)['story_mes'].items() if not k.startswith('SPEAKER')}

    def levels(self):
        """{kind of table and group: {level: experience in all}}"""
        out = collections.defaultdict(dict)
        for r in self.g.rows('exp_table').values(): out[r['type_id'], r['group_id']][r['lv']] = r['total_exp']
        return out

    def fights(self): return {i: tuple(sorted(collections.Counter(r['monster%d' % k] for k in range(1, 10) if r.get('monster%d' % k)).items())) for i, r in self.g.rows('monster_party').items()}


#: old field, its column in the Pixel Remaster, and how the one follows from the other: '' equal; 'half'; '7/10' rounded; 'item', 'spell' through the pairs
COLUMNS = {
    (1, 'monsters'): 'hp hp, damage attack, hits attack_count, accuracy accuracy_rate, critical critical_rate, absorb defense, evade evasion_rate, magic_defence magic_evasion_rate, experience exp, gil gill',
    (1, 'items'): 'damage attack, hit accuracy_rate, absorb defense, weight weight, price buy',
    (1, 'spells'): 'chance adding_hit_rate, power standard_value',
    (2, 'monsters'): 'hp hp, mp mp, attack attack, hits attack_count, accuracy accuracy_rate, defence defense, evade_count dodge_times, evade_chance evasion_rate, magic_count ability_defense, magic_chance ability_defense_rate, rank exp',
    (2, 'items'): 'power attack, chance accuracy_rate, defence defense, magic_defence ability_defense, magic_penalty ability_disturbed_rate, weight weight, price sell',
    (2, 'spells'): 'power standard_value, chance accuracy_rate',
    (3, 'monsters'): 'level lv, hp hp, exp exp, gil gill, attack attack, defence defense',
    (3, 'items'): 'power attack, chance accuracy_rate, price sell half',
    (3, 'spells'): 'chance accuracy_rate',
    (1, 'monsters', 'GBA'): 'hp hp, damage attack, hits attack_count, accuracy accuracy_rate, critical critical_rate, absorb defense, evade evasion_rate, magic_defence magic_evasion_rate, agility agility, intelligence intelligence, drop_chance drop_rate, experience exp, gil gill',
    (1, 'items', 'GBA'): 'damage attack, hit accuracy_rate, critical critical_rate, absorb defense, weight weight, price buy, sells_for sell',
    (1, 'characters', 'GBA'): 'hp hp, strength strength, agility agility, intelligence intelligence, stamina vitality, luck luck, hit accuracy_rate, evade evasion_rate, defends_magic magic_evasion_rate',
    (2, 'monsters', 'GBA'): 'hp hp, mp mp, attack attack, hits attack_count, accuracy accuracy_rate, defence defense, evade_count dodge_times, evade_chance evasion_rate, magic_count ability_defense, magic_chance ability_defense_rate',
    (2, 'items', 'GBA'): 'chance accuracy_rate, magic_penalty ability_disturbed_rate, defence defense, magic_defence ability_defense, weight weight',
    (2, 'characters'): 'hp hp, mp mp, strength strength, agility agility, stamina vitality, intelligence intelligence, spirit spirit, magic_power magic, evasion dodge_times, magic_defence ability_defense',
    (4, 'monsters', 'GBA'): 'level lv, hp hp, exp exp 7/10, gil gill, attack_multiplier attack_count, attack_chance accuracy_rate, attack attack, defence defense, magic_defence ability_defense, magic_power spirit, slowest agility',
    (4, 'characters'): 'level lv, hp hp, mp mp, strength strength, agility agility, vitality vitality, wisdom intelligence, will spirit',
    (6, 'characters'): 'vigor strength, speed agility, stamina vitality, magic magic, attack attack, defense defense, mdefense ability_defense, evade evasion_rate, mblock magic_evasion_rate',
    (3, 'monsters', 'DS'): 'hp hp, attack attack, defense defense, magic_defense ability_defense, strength strength, vitality vitality, agility agility, intellect intelligence, mind spirit, actions attack_count, drop_percent drop_rate, level lv',
    (3, 'items', 'DS'): 'attack attack, defense defense, magic_defense ability_defense, weight weight, strength_bonus strength, vitality_bonus vitality, agility_bonus agility, intellect_bonus intelligence, mind_bonus spirit, sale sell',
    (4, 'monsters'): 'level lv, hp hp, exp exp 7/10, gil gill, attack.0 attack_count, attack.1 accuracy_rate, attack.2 attack, defence.2 defense, magic_defence.2 ability_defense, magic_power spirit, speed.0 agility, drops.0 steal_content_id1 item',
    (4, 'items'): 'attack attack, hit accuracy_rate, defence defense, evasion evasion_rate, magic_defence ability_defense, magic_evasion ability_evasion_rate, spell trigger_ability_id spell, price sell half',
    (4, 'spells'): 'mp use_value, power standard_value, hit accuracy_rate, casting_time ability_wait',
    (5, 'monsters'): 'level lv, hp hp, mp mp, exp exp, gil gill, attack attack, multiplier attack_count, agility agility, magic magic, defence defense, evasion evasion_rate, magic_defence ability_defense, magic_evasion magic_evasion_rate, common_steal steal_content_id1 item, rare_steal steal_content_id2 item, rare_drop drop_content_id1 item',
    (5, 'items'): 'attack attack, defence defense, evasion evasion_rate, magic_defence ability_defense, magic_evasion ability_evasion_rate, weight weight, price buy',
    (5, 'spells'): 'mp_cost use_value low7, parameters.0 accuracy_rate, parameters.1 data_b',
    (5, 'jobs'): 'strength strength, agility agility, vitality vitality, magic magic',
    (6, 'monsters'): 'level lv, hp hp, mp mp, exp exp, gil gill, attack attack, hit accuracy_rate, magic ability_attack, defense defense, mdefense ability_defense, evade evasion_rate, mblock magic_evasion_rate, speed agility',
    (6, 'items'): 'price sell half',
    (6, 'spells'): 'mp use_value, power standard_value, hit accuracy_rate',
}
COLUMNS = {k: [(*(c.split() + [''])[:3],) for c in v.split(', ')] for k, v in COLUMNS.items()}


# -- the pairs

@functools.lru_cache(None)
def book():
    with open(os.path.join(HERE, '..', 'data', 'pr_concord.json'), encoding='utf-8') as f: return json.load(f)


def pairs(n, kind):
    """{old number: new number} of game ``n``; for meetings {new area (``monster_set``): old one}, since several new ones can be one old one; for maps {name of the floor: (old map, right, down, grade)}, since several floors can come from one old map."""
    v = book()['games'][str(n)][kind]
    if kind == 'maps': return {'Map_' + k: tuple(x) for k, x in v['floors'].items()}
    return {a + j: b + j for a, b, c in v.get('runs') or v['sets'] for j in range(c)}


def value(row, field):
    """A field of an old row; ``attack.1`` is the second number of a list."""
    name, _, k = field.partition('.'); v = row.get(name)
    if k: v = v[int(k)] if isinstance(v, (list, tuple)) and len(v) > int(k) else None
    return v if isinstance(v, int) else None


def expected(n, v, how):
    if how == 'half': return v // 2
    if how == '7/10': return (7 * v + 5) // 10
    if how == 'low7': return v & 127
    if how in ('item', 'spell'): return pairs(n, how + 's').get(v)
    return v


def compared(n, old, new, kind, among=''):
    """{old field: [rows equal, rows compared]} over the paired rows whose old value is not 0; and the rows that differ."""
    x, y = getattr(old, kind)(), getattr(new, kind)(); out = {}; other = collections.defaultdict(list)
    own = {i: i for i in y} if among else pairs(n, kind)                                                       # the later versions' rows come by the new numbers
    for field, column, how in COLUMNS[(n, kind) + ((among,) if among else ())]:
        good = of = 0
        for i, j in own.items():
            v = value(x[i][1], field) if i in x and j in y else None
            if not v: continue
            of += 1; want = expected(n, v, how); have = y[j][1].get(column); good += want == have
            if want != have: other[i, j].append((field, v, column, have))
        out[field] = [good, of]
    return out, other


# -- texts

def spoken(n, g):
    """{name of a line: (old message, grade)}. The book keeps them in the order of the names."""
    b = book()['games'][str(n)]['texts']; names = sorted(New(g).messages()); assert len(names) == len(b['to']), 'another edition: %d lines, not %d' % (len(names), len(b['to']))
    return {k: (v, c) for k, v, c in zip(names, b['to'], b['grades']) if v is not None}


def syllables(text):
    """Pairs of neighbours among the letters that are read the same everywhere: hiragana and katakana, small ones as large ones; Chinese characters part them."""
    text = re.sub(r'<[^>]*>|\\n|\([A-Z_0-9]+\)|[\s\u3000]', '', text); s = ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in text).translate(str.maketrans('ァィゥェォッャュョヮ', 'アイウエオツヤユヨワ'))
    return {s[i:i + 2] for i in range(len(s) - 1) if all('ア' <= c <= 'ヴ' for c in s[i:i + 2])}


def alike_texts(g, n, old, new):
    """Of the paired lines, how many of the pairs of syllables stand in the old message too, and how many in the message 40 further on: (own, stranger's), means over the lines with six such pairs or more."""
    x = {i: syllables(v) for i, v in old.messages().items()}; y = new.messages(); order = [i for i in x if x[i]]; at = {i: k for k, i in enumerate(order)}; own, other = [], []
    for k, (i, _c) in spoken(n, g).items():
        s = syllables(y[k])
        if len(s) >= 6 and i in at: own.append(len(s & x[i]) / len(s)); other.append(len(s & x[order[(at[i] + 40) % len(order)]]) / len(s))
    return sum(own) / len(own), sum(other) / len(other), len(own)


# -- scenes

def cover(scenes, lines):
    """The old events that together show these old messages, the one that shows most of them (and least besides) first."""
    by = collections.defaultdict(set); own = set(lines)
    for e, v in scenes.items():
        for m in v: by[m].add(e)
    left = {m for m in own if m in by}; out = []
    while left: e = max({x for m in left for x in by[m]}, key=lambda x: (len(left & set(scenes[x])) - 0.02 * len(set(scenes[x]) - own), -x)); out.append(e); left -= set(scenes[e])
    return out


def staged(n, g):
    """{scene of the Pixel Remaster (the number in sc_e_0008): [old messages of its HIGH lines]}"""
    out = collections.defaultdict(list)
    for k, (m, grade) in spoken(n, g).items():
        q = re.match(r'E(\d+)', k)
        if q and grade == 'H': out[int(q.group(1))].append(m)
    return out


def fights_told(n, g, old, new):
    """Scenes that start a fight on both sides: (the very fight, the same monsters, another)."""
    own = {int(k): v for k, v in book()['games'][str(n)]['scenes']['of'].items()}; told = old.scene_fights(); here = collections.defaultdict(set); party, fight, m = {i: dict(q) for i, q in new.fights().items()}, fighter(old), pairs(n, 'monsters'); out = [0, 0, 0]
    for path in g.scripts():
        name = os.path.basename(path).split('.')[0]; q = re.match(r'sc_e_(\d+)', name)
        if q: here[int(q.group(1))] |= {c.whole[0] for c in g.script(name).commands if c.name in ('Encount', 'EncountBoss')}
    for s, new_ones in here.items():
        olds = {f for e in own.get(s, ()) for f in told.get(e, ())}
        if olds and new_ones: out[0 if any(p - 1 in olds for p in new_ones) else 1 if any(comes_from(party[p], fight(f), m) for p in new_ones for f in olds) else 2] += 1
    return out


# -- maps

def follows(a, b):
    """How well two pictures made of squares agree, whatever numbers they use: 1 when squares are alike in the one exactly where they are alike in the other, 0 as by chance.
    The better of two measures: the adjusted Rand index, and the share of ``b`` that is known once ``a`` is known (less what chance gives)."""
    import math
    n = len(a); A, B, T = collections.Counter(a), collections.Counter(b), collections.Counter(zip(a, b))
    if len(A) < 3 or len(B) < 3: return 0.0
    two = lambda c: sum(v * (v - 1) for v in c.values()) / 2
    s, p, q = two(T), two(A), two(B); e = p * q / (n * (n - 1) / 2); m = (p + q) / 2; rand = (s - e) / (m - e) if m > e else 0.0
    known = sum(v / n * math.log(v * n / (A[x] * B[y])) for (x, y), v in T.items()); chance = min(known, (len(A) - 1) * (len(B) - 1) / (2 * n))
    return max(0.0, rand, (known - chance) / -sum(v / n * math.log(v / n) for v in B.values()))


def seen(old, floor, dx, dy, items, enough=0.6):
    """A floor laid over an old map: (how well the squares agree, chests at the same place, of them with the same content, ways and people at the same place)."""
    layers, chests, ways, people = old; w, h = floor.width, floor.height; best = 0.0; drawn = [0] * (w * h); sheets = [l.squares for l in floor.layers if len(l.squares) == w * h]
    for s in sheets: drawn = [d or v for d, v in zip(drawn, s)]
    total = sum(1 for d in drawn if d) or 1
    for g in sorted(sheets, key=lambda s: -len(set(s))) + [c for c in floor.collision.values() if len(c) == w * h]:
        for o in layers[:2]:
            if not o: continue
            at = [(x, y) for y in range(max(0, dy), min(h, len(o) + dy)) for x in range(max(0, dx), min(w, len(o[0]) + dx)) if drawn[y * w + x]]
            if len(at) >= 20 and len(at) / total > best: best = max(best, len(at) / total * min(1, len(at) / 60) * follows([o[y - dy][x - dx] for x, y in at], [g[y * w + x] for x, y in at]))
        if best >= enough: break
    spots = collections.defaultdict(set); box = []
    for t in floor.objects:
        k = t.values.get('object_type'); x, y = int(t.x // 16), int(t.y // 16)
        if k == 7: box.append((x, y, t.values.get('content_id'), t.values.get('content_num')))
        spots['way' if k in (0, 3, 20) else 'person' if k in (6, 17) else 'else'].add((x, y))
    pairs_ = beside(chests, box, dx, dy, items)
    return best, len(pairs_), sum(alike(o, b, items) for o, b in pairs_), len({(q[0] + dx, q[1] + dy) for q in ways} & spots['way']) + len({(x + dx, y + dy) for x, y in people} & spots['person'])


def contents(g, n):
    """What an old chest holds as the number of a content: the items, and from 1000 on the spells (FF5 has four in chests)."""
    content = {c['type_value']: i for i, c in g.rows('content').items() if c['type_id'] == 4}; return {**pairs(n, 'items'), **{1000 + a: content[b] for a, b in pairs(n, 'spells').items() if b in content}}


def alike(o, b, items): return items.get(o[2]) == b[2] if o[2] is not None else b[2] == 1 and o[3] == b[3]


def around(old, floor, dx, dy):
    """A world laid over an old one; a world has no edge, so what leaves it on one side comes in on the other. (The underworld of FF4 stands in a wider frame.)"""
    w, h = floor.width, floor.height; H, W = len(old), len(old[0]); best = 0.0
    for l in floor.layers:
        if len(l.squares) == w * h and len(set(l.squares)) > 2:
            at = [(x, y) for y in range(h) for x in range(w)] if (w, h) == (W, H) else [(x, y) for y in range(max(0, dy), min(h, H + dy)) for x in range(max(0, dx), min(w, W + dx))]
            best = max(best, follows([old[(y - dy) % H][(x - dx) % W] for x, y in at], [l.squares[y * w + x] for x, y in at]))
    return best


def beside(chests, box, dx, dy, items, near=8):
    """Old chests and new ones that belong together: first those with the same content, nearest first, then what is left by nearness alone. (The first game's rooms were drawn anew, so its chests moved a few squares.)"""
    out = []; left, free = list(range(len(chests))), list(range(len(box)))
    for same in (True, False):
        for far, i, j in sorted((max(abs(box[j][0] - chests[i][0] - dx), abs(box[j][1] - chests[i][1] - dy)), i, j) for i in left for j in free if not same or alike(chests[i], box[j], items)):
            if far <= near and i in left and j in free: out.append((chests[i], box[j])); left.remove(i); free.remove(j)
    return out


def chests(g, n, old, new):
    """Of the paired floors: [(floor, old map, old chest, new chest or None)] and the new chests without an old one."""
    m = old.maps(); items = contents(g, n); out = []; more = []; used = set()
    for k, (i, dx, dy, _grade) in pairs(n, 'maps').items():
        f = g.floor(floor_map(g, k), k); box = [(int(t.x // 16), int(t.y // 16), t.values.get('content_id'), t.values.get('content_num')) for t in f.objects if t.values.get('object_type') == 7]
        both = beside(m[i][1], box, dx, dy, items); out += [(k, i, o, b) for o, b in both]; used |= {(i, o[0], o[1]) for o, _ in both}; more += [(k, b) for b in box if not any(b is q for _, q in both)]
    paired = {v[0] for v in pairs(n, 'maps').values()}
    gone = [(i, o) for i in sorted(paired) for o in m[i][1] if (i, o[0], o[1]) not in used]
    return out, gone, more


def floor_map(g, k):
    """The package a floor lies in: Map_20011_3 belongs to Map_20011."""
    return where(g)[k]


@functools.lru_cache(None)
def where(g): return {k: m for m in g.maps for k in g.floors(m)}


# -- fights on the way

def comes_from(party, fight, monsters):
    """Can these monsters, {number: how many}, be this old fight, [(monster, fewest, most)]?"""
    least, most = collections.Counter(), collections.Counter()
    for m, lo, hi in fight: least[monsters.get(m, -m)] += lo; most[monsters.get(m, -m)] += hi
    return all(least[m] <= party.get(m, 0) <= most[m] for m in {**most, **party})


def likeness(olds, news, fight, monsters):
    """An old area, [(fight, chance)], beside a new one, [(monsters, weight)]: (share of the new fights that the old area can give, how far the chances lie apart: 0 the same, 1 nothing in common)."""
    total = sum(w for _, w in news); good = 0; was, now = collections.Counter(), collections.Counter()
    for f, c in olds: was[f] += c
    for p, w in news:
        f = max((f for f in was if comes_from(p, fight(f), monsters)), key=lambda f: was[f] - now[f], default=None)
        if f is not None: good += w; now[f] += w / total
    return good / total, sum(max(0, was[f] - now[f]) for f in was)


def areas(g, new):
    """{number of a monster_set: [({monster: how many}, weight)]}"""
    party = {i: dict(q) for i, q in new.fights().items()}
    return {i: v for i, v in ((i, [(party[s['monster_set%d' % j]], s['monster_set%d_rate' % j]) for j in range(1, 17) if s.get('monster_set%d' % j) in party]) for i, s in g.rows('monster_set').items()) if sum(w for _, w in v)}


def fighter(old):
    f = old.fights() if not hasattr(old, 'fight') else None; return functools.lru_cache(None)(old.fight if f is None else lambda i: f.get(i, []))


def met(g, n, old, new):
    """For the paired floors on which a step can start a battle: {floor: (old map, *likeness)}; None twice where only one of the two has fights."""
    m, sets, fight, out = pairs(n, 'monsters'), areas(g, new), fighter(old), {}
    for r in g.rows('map').values():
        k = r['map_name']
        if k not in pairs(n, 'maps'): continue
        i = pairs(n, 'maps')[k][0]; q = old.area(i); olds = old.meeting(q) if q is not None else []; news = sets.get(r['monster_set_id'], [])
        if olds or news: out[k] = (i, *(likeness(olds, news, fight, m) if olds and news else (None, None)))
    return out


# -- levels

def levels(n, old, new, late):
    """[(what is compared, equal, of)]: the experience for each level and what a level gives."""
    t = new.levels(); out = []; curve = {(r['group_id'], r['lv']): r for r in new.g.rows('growth_curve').values()}; whole = lambda table, i: int.from_bytes(bytes(old.r.row(table, i)), 'little')
    if n in (1, 3):
        x, y = late.levels(), t[1, 1]; first = 10 if n == 1 else 99; out.append(('experience up to level %d as in the later version' % first, sum(x[l] == y[l] for l in range(1, first + 1)), first))
        if n == 1: out.append(('from level 12 on a level costs half as much again', sum(abs(2 * (y[l] - y[l - 1]) - 3 * (x[l] - x[l - 1])) <= 1 for l in range(12, 100)), 88))
    if n == 4:
        good = of = hp = 0
        for k in range(1, 14):
            m = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 9, 11: 10, 12: 11, 13: 12}[k]; rows = late.r.levels(m)[1:]; of += len(rows)
            good += sum(t[1, k][r[0]] == (r[5] + 1) // 2 for r in rows); hp += sum((curve[k, r[0]]['hp_value1'], curve[k, r[0]]['hp_value2']) == r[1:3] for r in rows)
        out += [('experience half of the later version, rounded up, 13 characters', good, of), ('HP a level gives, least and most', hp, of)]
    if n == 5: out += [('experience', sum(t[1, 1][i + 1] == whole('exp', i) for i in range(99)), 99), ('HP by level', sum(curve[1, i + 1]['hp_value1'] == whole('hp', i) for i in range(99)), 99), ('MP by level', sum(curve[1, i + 1]['mp_value1'] == whole('mp', i) for i in range(99)), 99)]
    if n == 6: out += [('experience, eight times the old steps', sum(t[1, 1][i + 2] == 8 * sum(whole('experience', k) for k in range(i + 1)) for i in range(98)), 98), ('HP a level gives', sum(curve[1, i + 2]['hp_value1'] == whole('hp_growth', i) for i in range(98)), 98), ('MP a level gives', sum(curve[1, i + 2]['mp_value1'] == whole('mp_growth', i) for i in range(98)), 98)]
    return out


# -- the check

def check(g, n, folder, say=print):
    """Measures every pair again; True when the numbers are those of the book."""
    b = book()['games'][str(n)]; old = OLD[n](os.path.join(folder, FIRST[n])); new = New(g); ok = True

    def tell(text, good): nonlocal ok; ok &= bool(good); say('%s %s' % ('ok  ' if good else 'NOT ', text))
    tag, late = LATER.get(n, ('', None)); late = late and late(os.path.join(folder, late.PATH), new)
    for kind in ('monsters', 'items', 'spells', 'jobs', 'characters'):
        if kind not in b: continue
        x, y = getattr(old, kind)(), getattr(new, kind)(); p = pairs(n, kind)
        tell('%s: %d of %d paired, every number exists on both sides, none twice' % (kind, len(p), len(x)), set(p) <= set(x) and set(p.values()) <= set(y) and len(set(p.values())) == len(p) and len(x) == b[kind]['rows'])
        for among, side in (('', old), (tag, late)):
            if (n, kind) + ((among,) if among else ()) not in COLUMNS or not side: continue
            got = compared(n, side, new, kind, among)[0]
            tell('   %ssame: %s' % ({'GBA': 'Advance, ', 'DS': 'DS remake, '}.get(among, ''), ', '.join('%s %d/%d' % (f, *v) for f, v in got.items())), got == b[kind]['equal' + among])
    p = pairs(n, 'shops'); x, y, own = old.shops(), new.shops(), contents(g, n); like = [set(own.get(v, -v) for v in x[i]) == set(y[j]) for i, j in p.items()]
    tell('shops: %d of %d paired, %d with exactly the same goods' % (len(p), len(x), sum(like)), sum(like) == b['shops']['same'])
    for text, good, of in levels(n, old, new, late): tell('levels: %s: %d of %d' % (text, good, of), [good, of] in b['levels'])
    c = b['texts']; own, other, many = alike_texts(g, n, old, new); tell('texts: %d of %d lines come from %d of %d old messages (%d HIGH); of the syllables of %d of them %.2f stand in the old message, in a stranger %.2f' % (len(spoken(n, g)), len(c['to']), len({v for v in c['to'] if v is not None}), sum(bool(v) for v in old.messages().values()), c['grades'].count('H'), many, own, other), [round(own, 2), round(other, 2)] == c['alike'])
    if 'scenes' in b:
        s, c, x = old.scenes(), staged(n, g), {int(k): v for k, v in b['scenes']['of'].items()}; lines = [(m, any(m in s[e] for e in x.get(k, ()))) for k, v in c.items() for m in v]
        tell('scenes: %d of %d with old lines are %d old events or people; %d of their %d lines are said there' % (len(x), len(c), len({e for v in x.values() for e in v}), sum(ok_ for _, ok_ in lines), len(lines)), all(cover(s, c[k]) == v for k, v in x.items()) and [len(c), sum(ok_ for _, ok_ in lines), len(lines)] == b['scenes']['measured'])
        if n > 3: q = fights_told(n, g, old, new); tell('   where both start a fight: the very fight %d, the same monsters %d, another %d' % tuple(q), q == b['scenes']['fights'])
    if 'fights' in b:
        f, q, m = old.fights(), new.fights(), pairs(n, 'monsters'); p = pairs(n, 'fights'); most = lambda i: tuple(sorted(sum((collections.Counter({m.get(a, -a): hi}) for a, _lo, hi in f[i]), collections.Counter()).items()))
        tell('fights: %d of %d paired, all with the same monsters and numbers of them' % (len(p), sum(bool(v) for v in f.values())), all(most(i) == q[j] for i, j in p.items()))
    p, sets, fight = pairs(n, 'meetings'), areas(g, new), fighter(old); like = [likeness(old.meeting(q), sets[s], fight, pairs(n, 'monsters')) for s, q in p.items()]
    tell('meetings: %d of %d areas are an old one, every fight of theirs one of its fights; %d with the same chances' % (len(p), len(sets), sum(v[1] < 0.03 for v in like)), all(v[0] > 0.99 for v in like) and [len(sets), sum(v[1] < 0.03 for v in like)] == b['meetings']['measured'])
    W = old.worlds(); like = {k: round(around(W[w], g.floor(floor_map(g, 'Map_' + k), 'Map_' + k), dx, dy), 2) for k, (w, dx, dy) in b['worlds']['floors'].items()}
    tell('worlds: %d floors are %d of %d old worlds, moved but square for square: %.2f to %.2f of 1 alike' % (len(like), len({v[0] for v in b['worlds']['floors'].values()}), len(W), min(like.values()), max(like.values())), [min(like.values()), max(like.values())] == b['worlds']['alike'])
    M = old.maps(); S = old.songs(); bgm = {r['map_name']: r['bgm_id'] for r in g.rows('map').values()}; songs = pairs(n, 'songs'); more = {int(k): v for k, v in b['songs'].get('also', {}).items()}; items = contents(g, n)
    count = collections.Counter(); weak = []
    for k, (i, dx, dy, grade) in pairs(n, 'maps').items():
        v, boxes, same, points = seen(M[i], g.floor(floor_map(g, k), k), dx, dy, items); bears = v >= 0.35 or same >= 2 or boxes >= 1 and v >= 0.2 or points >= 3 or points >= 1 and v >= 0.2; count['floors'] += 1; count['by themselves'] += bears; count['HIGH'] += grade == 'H'
        if grade == 'H' and not bears: weak.append(k)
        if S[i] in songs and bgm.get(k): count['song'] += 1; count['same song'] += bgm[k] == songs[S[i]] or bgm[k] in more.get(S[i], ())
    tell('maps: %d floors laid over %d of %d old maps; %d agree by squares, chests, ways or people alone; of %d whose song is paired %d play it' % (count['floors'], len({v[0] for v in pairs(n, 'maps').values()}), len(M), count['by themselves'], count['song'], count['same song']),
         [count[c] for c in ('floors', 'by themselves', 'song', 'same song')] == b['maps']['measured'])
    c = chests(g, n, old, new); same = sum(alike(o, q, items) for _k, _i, o, q in c[0]); tell('chests of these maps: %d stand on both sides, %d of them with the same content; %d gone, %d new' % (len(c[0]), same, len(c[1]), len(c[2])), [len(c[0]), same, len(c[1]), len(c[2])] == b['maps']['chests'])
    e = [v for v in met(g, n, old, new).values()]; both = [v for v in e if v[1] is not None]; e = [len(both), sum(v[1] > 0.999 for v in both), sum(v[2] < 0.01 for v in both), len(e) - len(both)]
    tell('fights met on them: %d floors have some in both; on %d every new fight is one of the old map\'s, on %d with the same chances; %d have fights in one of the two only' % tuple(e), e == b['maps']['met'])
    if weak: say('     leaning on their neighbours: ' + ' '.join(weak[:12]) + (' and %d more' % (len(weak) - 12) if len(weak) > 12 else ''))
    return ok


def summary():
    for n, b in book()['games'].items():
        print('FINAL FANTASY %s, beside %s' % (ROMAN[int(n)], b['lead']))
        for kind in ('monsters', 'items', 'spells', 'jobs', 'characters', 'shops', 'fights', 'songs'):
            if kind in b: p = pairs(int(n), kind); print('  %-9s %4d of %4d' % (kind, len(p), b[kind]['rows']))
        print('  %-9s %4d of %4d new areas are an old one' % ('meetings', len(pairs(int(n), 'meetings')), b['meetings']['measured'][0])); w = b['worlds']; print('  %-9s %4d floors on %d of %d old worlds' % ('worlds', len(w['floors']), len({v[0] for v in w['floors'].values()}), w['rows']))
        x = b['texts']; print('  %-9s %4d of %4d lines, from %d old messages (%d HIGH)' % ('texts', sum(v is not None for v in x['to']), len(x['to']), len({v for v in x['to'] if v is not None}), x['grades'].count('H')))
        if 'scenes' in b: print('  %-9s %4d of %4d with old lines, by old events' % ('scenes', len(b['scenes']['of']), b['scenes']['measured'][0]))
        m = pairs(int(n), 'maps'); print('  %-9s %4d floors on %d of %d old maps (%s)' % ('maps', len(m), len({v[0] for v in m.values()}), b['maps']['rows'], ', '.join('%d %s' % (sum(v[3] == g for v in m.values()), w) for g, w in (('H', 'HIGH'), ('M', 'MEDIUM'), ('L', 'LOW')))))


def left_behind(n, g, older):
    """What monsters leave and what can be stolen from them, beside the version that the numbers come from: [(what, rows equal, rows compared)], and what differs [(monster, words)]."""
    new = g.rows('monster'); first = lambda: OLD[n](os.path.join(older, FIRST[n])); things = pairs(n, 'items'); met = pairs(n, 'monsters'); name = lambda c: New(g)._name('content', c, 'en') if c else 'nothing'; count = collections.OrderedDict(); other = []
    drop = lambda b, k: new[b]['drop_content_id%d' % k]; steal = lambda b, k: new[b]['steal_content_id%d' % k]
    def note(what, same): v = count.setdefault(what, [0, 0]); v[0] += bool(same); v[1] += 1; return same
    if n == 1:
        d = Dawn(os.path.join(older, Dawn.PATH), New(g)); plain = lambda s: re.sub(r'[^a-z0-9]', '', re.sub('<[^>]*>', '', s).lower())
        for b, (_name, r) in d.monsters().items():
            note('chance (Dawn of Souls)', r['drop_chance'] == new[b]['drop_rate']); was = plain(d.r.named(('items', 'weapons', 'armour')[r['drop_kind'] - 1], r['drop'])) if r['drop_kind'] else ''
            if was and not note('thing (Dawn of Souls)', was == plain(name(drop(b, 1)))): other.append((b, '%s > %s' % (was, name(drop(b, 1)))))
    if n == 2:
        r = first().r
        for a, b in met.items():
            for k, v in enumerate(r.row('rewards', r.row('rewards_of', a)['row']).values(), 1):
                if v >= 0xF0: note('sum of gil, half as much again', drop(b, k) == 1 and new[b]['drop_content_id%d_value' % k] == r.gil(v & 15) * 3 // 2)
                elif v and not note('thing', things.get(v) == drop(b, k)): other.append((b, 'place %d: %s' % (k, name(drop(b, k)))))
    if n == 3:
        d = Remake3(os.path.join(older, Remake3.PATH), New(g))
        with open(os.path.join(HERE, '..', 'data', 'ff3_editions.json'), encoding='utf-8') as f: to = json.load(f)['things']['to']
        own = {v: things[i] for i, v in enumerate(to) if v and i in things}; table = {r['number']: r for r in d.g.table('drop_item_table')}
        for b, (_name, r) in d.monsters().items():
            if b not in new or r['drop_table'] not in table: continue
            note('chance (DS)', r['drop_percent'] == new[b]['drop_rate']); was = [own.get(table[r['drop_table']]['item_%d' % k], 0) for k in range(1, 9)]
            note('stolen: the first four places', [steal(b, k) for k in (1, 2, 3, 4)] == [drop(b, k) for k in (1, 2, 3, 4)])
            if not note('eight places (DS)', was == [drop(b, k) for k in range(1, 9)]): other.append((b, ', '.join(dict.fromkeys(map(name, was))) + ' > ' + ', '.join(dict.fromkeys(name(drop(b, k)) for k in range(1, 9)))))
    if n == 4:
        old = first().monsters()
        for a, b in met.items():
            r = old[a][1]; was = [things.get(v, 0) for v in r['drops']]; now = [drop(b, k) for k in (1, 2, 3, 4)]
            if not r['drop_chance']: note('never on the cartridge: no thing in the row', not any(now)); continue
            if not note('four places', was == now): other.append((b, 'places in another order' if sorted(was) == sorted(now) else '%s > %s' % (', '.join(map(name, was)), ', '.join(map(name, now)))))
            note('chance 5 in a hundred is 6 now', r['drop_chance'] == 1 and new[b]['drop_rate'] == 6)
    if n in (5, 6):
        old = first().monsters(); none = 0 if n == 5 else 255
        for a, b in met.items():
            if a not in old: continue
            r = old[a][1]
            for what, key, now in (('stolen', 'common_steal' if n == 5 else 'steal', steal(b, 1)), ('stolen, rare', 'rare_steal' if n == 5 else 'steal_rare', steal(b, 2)), ('left, rare', 'rare_drop' if n == 5 else 'drop_rare', drop(b, 1 if n == 5 else 2)), ('left', 'drop', drop(b, 2 if n == 5 else 1))):
                if r[key] != none and not note(what, things.get(r[key]) == now): other.append((b, '%s: %s > %s' % (what, name(things.get(r[key], 0)), name(now))))
    return count, other


def taught(n, g, older):
    """What is learned and at what price, beside the cartridge (FF4 to FF6): the same form as ``left_behind``."""
    old = OLD[n](os.path.join(older, FIRST[n])); con = g.rows('content'); rows = g.table('learning').rows; count = collections.OrderedDict(); other = []; what_of = lambda r: con[r['content_id']]['type_value']
    def note(what, same, words=''):
        v = count.setdefault(what, [0, 0]); v[0] += bool(same); v[1] += 1
        if not same: other.append((what, words))
    if n == 4:
        spells = pairs(4, 'spells'); jobs = collections.defaultdict(set)
        for r in rows: jobs[r['job_id']].add((r['value1'], what_of(r)))
        for k in range(13):
            was = {(level, spells.get(v)) for level, v in old.r.learned(k)}
            if was:
                j = max(jobs, key=lambda j: len(was & jobs[j]))
                for level, v in sorted(was): note('spells by level', (level, v) in jobs[j], '%s, %s: level %d > %s' % (New(g)._name('job', j, 'en'), New(g)._name('ability', v, 'en'), level, [a for a, b in jobs[j] if b == v]))
    if n == 5:
        jobs = pairs(5, 'jobs'); price = collections.defaultdict(dict); at = 0; has = collections.Counter(r['job_id'] for r in rows); fights = pairs(5, 'fights'); parties = g.rows('monster_party')
        for r in g.table('exp_table').rows:
            if r['type_id'] == 101: price[r['group_id']][r['lv']] = r['total_exp']
        for j in range(22):
            many = bytes(old.r.row('abp_counts', j))[0]; t = [0, *(price[jobs[j]][k] for k in sorted(price[jobs[j]]))]; note('lessons of a job', many == has[jobs[j]] == len(t) - 1)
            for k in range(many): v = old.row('abp_lists', at + k)['abp']; note('ability points for a lesson', v == t[k + 1] - t[k], '%s, lesson %d: %d > %d' % (New(g)._name('job', jobs[j], 'en'), k + 1, v, t[k + 1] - t[k]))
            at += many
        for a, b in fights.items():
            if a < 512 and b in parties: note('ability points of a fight', old.row('formations', a)['abp'] == parties[b]['get_ap'])
    if n == 6:
        spells, things, fights = (pairs(6, k) for k in ('spells', 'items', 'fights')); parties = g.rows('monster_party'); espers = collections.defaultdict(dict); level = collections.defaultdict(set); gear = {(r['value1'], what_of(r), r['value2']) for r in rows if r['type_id'] == 4}
        for r in rows:
            if r['type_id'] == 2: espers[r['value1']][what_of(r)] = r['value2']
            if r['type_id'] == 1: level[r['job_id']].add((r['value1'], what_of(r)))
        for i in range(27): e = old.row('espers', i); was = {spells.get(e['spell_%d' % k]): e['rate_%d' % k] for k in range(1, 6) if e['spell_%d' % k] != 255}; note('lessons of an esper', was in espers.values(), str(i))
        for t, j in (('natural_magic_1', 1), ('natural_magic_2', 7)):
            for i in range(16): v = old.row(t, i); note('spells by level', v['level'] == 1 or (v['level'], spells.get(v['spell'])) in level[j] , '%s %d' % (t, i))
        for t, j in (('bushido_levels', 3), ('blitz_levels', 6)):
            for i in range(8): v = old.row(t, i)['level']; note('levels of Bushido and Blitz', v in {a for a, _b in level[j]}, '%s %d' % (t, v))
        for i, (_name, v) in old.items().items():
            if v['teach_rate']: note('lessons of things worn', (things.get(i), spells.get(v['teach']), v['teach_rate']) in gear, str(i))
        for a, b in fights.items():
            if a < 512 and b in parties: note('magic points of a fight', old.row('magic_points', a)['points'] == parties[b]['get_value'])
    return count, other


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game', nargs='?'); a.add_argument('--older', metavar='ANALYSIS_FOLDER')
    a.add_argument('--check', action='store_true'); a.add_argument('--summary', action='store_true'); a.add_argument('--of', nargs=3, metavar=('GAME', 'KIND', 'NUMBER')); a.add_argument('--back', action='store_true')
    a.add_argument('--changed', metavar='KIND', choices=('monsters', 'items', 'spells', 'jobs', 'characters')); a.add_argument('--later', action='store_true'); a.add_argument('--line', metavar='NAME'); a.add_argument('--chests', action='store_true'); a.add_argument('--left', action='store_true'); a.add_argument('--taught', action='store_true'); a = a.parse_args()
    if a.summary or not (a.game or a.of): return summary()
    if a.of:
        n, kind, i = int(a.of[0]), a.of[1], a.of[2]; p = pairs(n, kind)
        if kind == 'maps': print(p.get(i) if a.back else [(k, *v[1:]) for k, v in p.items() if v[0] == int(i)])
        else: print({v: k for k, v in p.items()}.get(int(i)) if a.back else p.get(int(i)))
        return
    if not a.older: sys.exit('--older: the folder with the older versions')
    g = pr_game.Game(a.game); n = g.number
    if a.check: sys.exit(0 if check(g, n, a.older) else 1)
    for wanted, tell in ((a.left, left_behind), (a.taught and n > 3, taught)):
        if wanted:
            count, other = tell(n, g, a.older)
            for k, (same, of) in count.items(): print('%-46s %4d of %4d' % (k, same, of))
            for i, words in other: print('  %s  %s' % ('%4d %-20s' % (i, New(g)._name('monster', i, 'en')) if tell is left_behind else i, words))
    if a.left or a.taught: return
    old, new = OLD[n](os.path.join(a.older, FIRST[n])), New(g)
    if a.line: v = spoken(n, g).get(a.line); print('%s\n%s' % (new.messages()[a.line], 'no partner' if v is None else 'old message %d (%s)\n%s' % (v[0], {'H': 'HIGH', 'M': 'MEDIUM'}[v[1]], old.messages()[v[0]])))
    if a.changed:
        tag, late = LATER.get(n, ('', None)) if a.later else ('', None); side = late(os.path.join(a.older, late.PATH), new) if late else old
        for (i, j), rows in sorted(compared(n, side, new, a.changed, tag)[1].items()): print('%4d > %4d  %-24s %s' % (i, j, re.sub('<[^>]*>', '', getattr(new, a.changed)()[j][0](lang='en')), ', '.join('%s %d > %s' % (f, v, h) for f, v, _c, h in rows)))
    if a.chests:
        items = contents(g, n); both, gone, more = chests(g, n, old, new); name = lambda c, k: '%d gil' % k if c == 1 else New(g)._name('content', c, 'en'); was = lambda o: '%d gil' % o[3] if o[2] is None else name(items[o[2]], 1) if o[2] in items else 'item %d' % o[2]
        for k, i, o, b in both:
            if not alike(o, b, items): print('%-16s old map %3d  %-20s > %s' % (k, i, was(o), name(b[2], b[3])))
        for i, o in gone: print('old map %3d at %d, %d: %s has no chest here any more' % (i, o[0], o[1], was(o)))
        for k, b in more: print('%-16s new at %d, %d: %s' % (k, b[0], b[1], name(b[2], b[3])))


if __name__ == '__main__': main()
