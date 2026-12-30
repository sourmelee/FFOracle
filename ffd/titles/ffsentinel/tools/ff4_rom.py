#!/usr/bin/env python3
"""Read Final Fantasy IV for SNES: Japan (CRC32 21027c5d), Easy Type (6cda700c), USA 1.0 and rev 1 (Final Fantasy II).

  python3 -B tools/ff4_rom.py ROM --check                    # every record, script and text must end where the next begins
  python3 -B tools/ff4_rom.py ROM --tables                   # table list with places
  python3 -B tools/ff4_rom.py ROM --table spells --row 29    # one record, fields named by the schema
  python3 -B tools/ff4_rom.py ROM --names items              # every name of a kind
  python3 -B tools/ff4_rom.py ROM --monster 160              # a monster with its script in words
  python3 -B tools/ff4_rom.py ROM --script 16                # an event script in words
  python3 -B tools/ff4_rom.py ROM --map 36                   # header, people, treasure, doors of a map
  python3 -B tools/ff4_rom.py ROM --text 0 | --map-text 36
  python3 -B tools/ff4_rom.py ROM --phone FF4O.jar           # monsters beside the S!-appli version
  python3 -B tools/ff4_rom.py ROM --beside OTHER.sfc         # every difference between two cartridges

Tables: schemas/ff4_snes.json; commands: data/ff4_snes_event_commands.json. Evidence: docs/games/ff4-snes.md.
Read-only; prints short records of your own file (clean-room rule).
"""
import argparse, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)

# -- letters: the font at 0A/F000 in its own order (names shared with the S!-appli version give 137 of them, the picture the rest)
GLYPHS = {0x0F: '\u30f4', 0x7B: 'を', 0xFF: ' ', **dict(zip(range(0x76, 0x7B), 'mHP『』')), **dict(zip(range(0xC0, 0xCA), '‥。ー‥！？％／：」'))}
GLYPHS.update({0x10 + i: c for i, c in enumerate('がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポ')})
GLYPHS.update({0x42 + i: chr(65 + i) for i in range(26)}); GLYPHS.update({0x5C + i: chr(97 + i) for i in range(26)}); GLYPHS.update({0x7C + i: c for i, c in enumerate('っゃゅょ')}); GLYPHS.update({0x80 + i: chr(48 + i) for i in range(10)})
GLYPHS.update({0x8A + i: c for i, c in enumerate('あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわん')})
GLYPHS.update({0xB7 + i: c for i, c in enumerate('ァィ「ェォッャュョ')})
ENGLISH = {**GLYPHS, **dict(zip(range(0xC0, 0xCA), '\'.-\u2026!?%/:,')), **{0x79 + i: '' for i in range(7)}}          # the American font; 8A to BF and CA to FE are pairs of letters there
GLYPHS.update({0xCA + i: c for i, c in enumerate('アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン')})
KINDS = {'monsters': ('monster_names',), 'items': ('item_names',), 'spells': ('spell_names', 'attack_names'), 'jobs': ('job_names',), 'commands': ('command_names',)}
ICONS = {'item_names', 'spell_names'}                                         # their first character is a picture
CONDITION = ('{who} is {status}', 'HP of {who} below {hp}', 'variable {b1} is {b2}', '{who} {state}', 'kind {b2}: {left}', 'formation {formation}', 'only this kind is left',
             '{who} used {command}{element}', 'one of the last eight actions was {command}{element}', 'condition 9', 'was hurt', 'alone')
WHO = {0x16: 'its kind', 0x17: 'self', 0x18: 'party', 0x19: 'party', 0x1A: 'kind a', 0x1B: 'kind b', 0x1C: 'kind c', 0x1D: 'anyone', 0x1E: 'anyone else', 0x1F: 'monsters', 0x20: 'other monsters', 0x21: 'front row', 0x22: 'back row',
       0x23: 'other monsters', 0x24: 'monsters', 0x25: 'kind a', 0x26: 'kind b', 0x27: 'kind c', 0x28: 'front row', 0x29: 'back row', 0x2E: 'party', 0x2F: 'monsters'}
TARGET = {0x16: 'self', 0x17: 'all monsters', 0x18: 'other monsters', 0x19: 'kind a', 0x1A: 'kind b', 0x1B: 'kind c', 0x1C: 'front row', 0x1D: 'back row', 0x1E: 'held monsters', 0x1F: 'sleeping monsters', 0x20: 'confused monsters',
          0x21: 'weak monsters', 0x22: 'anyone', 0x23: 'anyone else', 0x24: 'a monster', 0x25: 'another monster', 0x26: 'one of the front row', 0x27: 'one of the back row', 0x28: 'party', 0x29: 'fallen monsters'}
SETS = {0xE8: 'race', 0xE9: 'attack', 0xEA: 'defence', 0xEB: 'magic defence', 0xEC: 'speed', 0xED: 'resistance', 0xEE: 'magic power', 0xEF: 'weakness', 0xF0: 'picture', 0xF1: 'short message', 0xF2: 'message', 0xF3: 'song'}


def data(name):
    with open(os.path.join(TOP, name), encoding='utf-8') as f: return json.load(f)


class Rom:
    def __init__(self, path, b=None):
        if b is None:
            with open(path, 'rb') as f: b = f.read()
        if len(b) % 0x8000 == 0x200: b = b[0x200:]                            # a copier's header
        name = bytes(b[0x7FC0:0x7FD5]).rstrip()
        self.edition = {b'FINAL FANTASY 4': 'japan', b'FINAL FANTASY 4 EASY': 'easy', b'FINAL FANTASY II': 'usa', b'FINAL FANTASY 2': 'usa'}.get(name)
        if not self.edition: raise ValueError('not an FF4 cartridge')
        self.b = b; self.schema = data('schemas/ff4_snes.json'); self.tables = self.schema['tables']; self.moved = self.schema['moved'].get(self.edition, {}); self._names = {}
        self.usa = self.edition == 'usa'; self.glyphs = ENGLISH if self.usa else GLYPHS

    def u(self, p, n=2): return int.from_bytes(self.b[p:p + n], 'little')

    # -- tables -----------------------------------------------------------------------------------
    def table(self, name): t = self.tables[name]; m = self.moved.get(name, {}); return int(m.get('at') or t['japan'], 16), m.get('record') or t['record'], t['count']

    def row(self, name, i):
        at, n, count = self.table(name)
        if not 0 <= i < count: raise IndexError('%s has %d rows' % (name, count))
        return self.b[at + n * i:at + n * i + n]

    def fields(self, name, i):
        r = self.row(name, i); out = {}
        for f in self.tables[name].get('fields', ()):
            k = f['type']; n = int(k[1:]) // 8; v = int.from_bytes(r[f['at']:f['at'] + n], 'little', signed=k[0] == 'i'); mask = int(f.get('mask', '0'), 16)
            out[f['name']] = (v & mask) // (mask & -mask) if mask else v
        return out

    def bits(self, kind, v): return ', '.join(n or 'bit %d' % i for i, n in enumerate(self.schema['bitsets'][kind]) if v >> i & 1) or '-'

    def price(self, i): v = self.b[self.table('prices')[0] + i]; return (v & 0x7F) * 1000 if v & 0x80 else v * 10

    # -- text -------------------------------------------------------------------------------------
    def small(self, raw): return ''.join(self.glyphs.get(c, '<%02x>' % c) for c in raw)

    def names(self, kind, plain=False):
        """Names of a kind. Items that share a name, as many American ones do, get the word for the picture in front of it: "Iron (shield)"; `plain`: as written."""
        if (kind, plain) not in self._names:
            out, icons = [], []
            for t in KINDS[kind]:
                at, n, count = self.table(t); k = t in ICONS; out += [self.small(self.b[at + n * i + k:at + n * i + n]).strip() for i in range(count)]; icons += [self.schema['words']['icon'].get(str(self.b[at + n * i])) for i in range(count)]
            if kind == 'items' and not plain: twice = {x for x in out if x and out.count(x) > 1}; out = ['%s (%s)' % (x, word) if x in twice and word else x for x, word in zip(out, icons)]
            self._names[kind, plain] = out
        return self._names[kind, plain]

    def member(self, i): m = self.schema['members']; return m[i] if 0 < i < len(m) else 'member %d' % i

    def words(self, p):
        """Text up to its closing 00, and where it ends (00/B459)."""
        b = self.b; out = ''
        while b[p]:
            c = b[p]
            if c == 1: out += '\n'
            elif c == 2: out += ' ' * b[p + 1]; p += 1
            elif c == 3: out += '<song %d>' % b[p + 1]; p += 1
            elif c == 4: out += '<%s>' % self.small(self.row('names', b[p + 1])).strip() if b[p + 1] < 14 else '<name %d>' % b[p + 1]; p += 1
            elif c == 5: out += '<wait %d>' % b[p + 1]; p += 1
            elif c == 6: out += '<clear>'
            elif c == 7: out += '<item>'
            elif c == 8: out += '<number>'
            elif c == 9 and self.usa: out += '\n'
            elif c == 0xC3: out += '\u2026'                                       # two characters wide
            elif self.usa and (0x8A <= c < 0xC0 or 0xCA <= c < 0xFF): out += self.small(b[0x99700 + 2 * (c - 0x80):][:2])   # 00/B2DC
            else: out += self.glyphs.get(c, '<%02x>' % c)
            p += 1
        return out, p + 1

    def message_at(self, i, bank=1):
        if bank == 3: return 0x9A700 + self.u(0x9A500 + 2 * i)
        return 0x80400 + self.u(0x80000 + 2 * i)

    def message(self, i, bank=1): return self.words(self.message_at(i, bank))[0]

    def map_messages(self, m):
        """The messages of a map: they follow each other up to the next map's."""
        t = [self.u(0x88000 + 2 * k) for k in range(384)]; a = t[m]; end = min([x for x in t if x > a], default=self.text_end - 0x88300); p, stop, out = 0x88300 + a, 0x88300 + end, []
        while p < stop: s, p = self.words(p); out.append(s)
        return out

    text_end = 0x90000

    def battle_text(self, i, table='battle_messages'):
        """What monsters say in battle; `battle_lines`: what the battle itself says; `status_names`."""
        at = self.table(table)[0]; return self.words((at & ~0x7FFF) - 0x8000 + self.fields(table, i)['place'])[0] if i < self.table(table)[2] else ''

    # -- monsters ---------------------------------------------------------------------------------
    def monster_at(self, i): return 0x72860 + self.u(0x726A0 + 2 * i) - 0xA860

    def monster_bytes(self, i):
        """(offset, length) of a record: nine bytes, a byte of flags and what they announce (03/8FCA)."""
        at = self.monster_at(i); k = self.b[at + 9]; n = 10
        if k & 0x80: n += 3
        if k & 0x40: n += 3
        return at, n + sum(bool(k & x) for x in (0x20, 0x10, 0x08, 0x04))

    def monster(self, i):
        at, n = self.monster_bytes(i); b = self.b[at:at + n]; st = lambda k: list(self.row('monster_stats', k)); d = self.row('monster_speeds', b[6] & 0x3F)
        o = dict(name=self.names('monsters')[i], level=b[0] & 0x7F, boss=b[0] >> 7, hp=b[1] | b[2] << 8, exp=self.fields('monster_exp', i)['exp'], gil=self.fields('monster_gil', i)['gil'], attack=st(b[3]), defence=st(b[4]), magic_defence=st(b[5]),
                 speed=list(d), speed_bits=b[6] >> 6, drop_chance=b[7] >> 6, drops=list(self.row('drops', b[7] & 0x3F)), scripts=b[8], attack_element=0, attack_status=0, resists=0, immune=0, weak=0, magic_power=0, race=0, reactions=None)
        k, p = b[9], 10
        if k & 0x80: o['attack_element'] = b[p]; o['attack_status'] = b[p + 1] | b[p + 2] << 8; p += 3
        if k & 0x40: o['resists'] = b[p]; o['immune'] = b[p + 1] | b[p + 2] << 8; p += 3
        for x, key in ((0x20, 'weak'), (0x10, 'magic_power'), (8, 'race'), (4, 'reactions')):
            if k & x: o[key] = b[p]; p += 1
        return o

    def _lists(self, base, index):
        """The index-th list closed by FF (03/8443)."""
        p = base
        for _ in range(index): p = self.b.index(0xFF, p) + 1
        return p, self.b[p:self.b.index(0xFF, p)]

    def condition(self, i):
        t, who, b1, b2 = self.b[0x76700 + 4 * i:0x76704 + 4 * i]; name = WHO.get(who & 0x7F) or self.member(who & 0x7F)
        if t >= len(CONDITION): return 'always'
        return CONDITION[t].format(who=('every one of ' if who & 0x80 else '') + name, b1=b1, b2=b2, status=self.bits('status' if b1 < 2 else 'status_2', b2 << 8 * (b1 & 1)), hp='its most' if b2 >= 17 else self.u(0x76000 + 2 * b2) if b2 < 24 else '?',
            state=('is there', 'is gone', 'stands alone')[min(b1, 2)], left=('none left', 'left with others', 'only kind left')[min(b1, 2)], formation=b1 << 8 | b2,
            command=self.names('commands')[b1 - 0xC0] if 0xC0 <= b1 < 0xDE else 'command %02x' % b1, element=' with ' + self.bits('element', b2) if b2 else '')

    def battle_steps(self, raw):
        """[(bytes, words)] of a monster script."""
        out = []; p = 0; names = self.names('commands')
        while p < len(raw):
            c = raw[p]; a = raw[p + 1] if p + 1 < len(raw) else 0; n = 1
            if c < 0xC0: t = self.names('spells')[c]
            elif c < 0xE8: t = names[c - 0xC0] if c < 0xDE and names[c - 0xC0] else 'do nothing' if c == 0xE1 else 'command %02x' % c
            elif c == 0xF0: t = 'picture%s: %d' % (' of kind ' + 'abcd'[a >> 6] if a >> 6 else '', a & 63); n = 2             # 02/CCA2: the plan that this kind shows from now on
            elif c < 0xF4: t = '%s: %s' % (SETS[c], self.bits('race', a) if c == 0xE8 else self.bits('resistance', a) if c == 0xED else self.bits('weakness', a) if c == 0xEF else '%d "%s"' % (a, self.battle_text(a)) if c in (0xF1, 0xF2) else a); n = 2
            elif c < 0xF8: t = 'variable %d %s %d' % (c - 0xF4, '=' if a & 0x80 else '-' if a & 0x40 else '+', a & 0x3F); n = 2
            elif c == 0xF9: t = 'at %s:' % (TARGET.get(a) or self.member(a)); n = 2
            else: t = {0xFB: 'then', 0xFC: 'chain ends', 0xFD: 'chain', 0xFE: 'next turn'}.get(c, '<%02x>' % c)
            out.append((bytes(raw[p:p + n]), t)); p += n
        return out

    def battle_script(self, raw): return [t for _r, t in self.battle_steps(raw)]

    def pairs(self, index, moon=False):
        """[(numbers of the conditions, script bytes)] of a set (03/9198); `moon`: the second bank of scripts."""
        _p, s = self._lists(0x76030, index); return [(bytes(self._lists(0x76600, s[k])[1]), bytes(self._lists(0x736C0 if moon else 0x76900, s[k + 1])[1])) for k in range(0, len(s) - 1, 2)]

    def scripts(self, index, moon=False):
        """[(conditions, script)] of a set, in words."""
        return [([self.condition(x) for x in c], self.battle_script(r)) for c, r in self.pairs(index, moon)]

    # -- events -----------------------------------------------------------------------------------
    _commands = None

    def commands(self):
        if Rom._commands is None: Rom._commands = data('data/ff4_snes_event_commands.json')
        return Rom._commands

    @staticmethod
    def command_length(b, p):
        c = b[p]
        if c == 0xEB: return 3 + b[p + 2]                                     # times, how many bytes, those bytes
        return 1 if c < 0xDB or c == 0xFF else 3 if c == 0xE2 else 5 if c == 0xFE else 2

    def script_at(self, i): return 0x90200 + self.u(0x90000 + 2 * i)

    def script_bytes(self, p):
        out = []
        while True:
            n = self.command_length(self.b, p); out.append((p, self.b[p:p + n])); p += n
            if out[-1][1][0] == 0xFF: return out, p

    def operand(self, kind, v):
        if kind == 'item': return self.names('items')[v]
        if kind == 'spell': return self.names('spells')[v]
        if kind == 'member': return self.member(v)
        if kind == 'status': return self.bits('status', v)
        if kind == 'price': return '%d gil' % self.fields('inns', v)['gil'] if v < 9 else v
        if kind in ('tens', 'hundreds'): return 'all' if v == 0xFE else v * (10 if kind == 'tens' else 100)
        if kind == 'message': return '%d "%s"' % (v, self.message(v))
        if kind == 'message_2': return '%d "%s"' % (v + 256, self.message(v + 256))
        if kind == 'message_3': return '%d "%s"' % (v, self.message(v, 3))
        return v

    def command_words(self, raw):
        t = self.commands(); c = raw[0]
        if c < 0xC0: return 'person %d: %s' % (c >> 4, t['person'][c & 15])
        if c < 0xD0: return 'player: ' + t['player'][c & 15]
        if c == 0xEB:
            q, out = 3, []
            while q < len(raw): n = self.command_length(raw, q); out.append(self.command_words(raw[q:q + n])); q += n
            return '%d times (%s)' % (raw[1], '; '.join(out))
        if c == 0xFE:
            m, x, y, how = raw[1:5]
            if m >= 0xFB: return 'go to %s %d, %d' % (('overworld', 'underworld', 'moon', 'world 3', 'world 4')[m - 0xFB], x, y)
            return 'go to map %d %d, %d' % (m | (how & 0x80) << 1, x & 0x3F, y)
        n, *kinds = t['commands'].get('%02X' % c, ['<%02x>' % c]); return ' '.join([n] + [str(self.operand(k, v)) for k, v in zip(kinds, raw[1:])])

    def script(self, i): return [self.command_words(r) for _p, r in self.script_bytes(self.script_at(i))[0]]

    def conditional(self, base, start, end):
        """[(flags that must be on, flags that must be off, script)] of a point or person, then the messages a person can say (command EE). 00/F263: behind FE a flag that must be on (00/F282 leaves the row when it is off), alone one that must be off (00/F28C)."""
        p, out = base + start, []
        while p < base + end and not (out and not out[-1][0] and not out[-1][1]):
            on, off = [], []
            while self.b[p] != 0xFF:
                if self.b[p] == 0xFE: on.append(self.b[p + 1]); p += 2
                else: off.append(self.b[p]); p += 1
            if p + 1 < base + end: out.append((on, off, self.b[p + 1]))
            p += 2
        return out, self.b[p:base + end]

    def _list(self, table, count, base, end, i):
        t = [self.u(self.table(table)[0] + 2 * k) for k in range(count)]; more = [x for x in t if x > t[i]]; rows, left = self.conditional(base, t[i], min(more, default=end - base)); return rows, left if more else b''

    def talk(self, person):
        """What a person does when spoken to: [(flags on, flags off, script)] and the numbers of the messages that command EE shows, among those of the map (00/F2C7)."""
        rows, left = self._list('npc_talk', 512, 0x99C00, self.table('shops')[0], person); return rows, list(left)

    def point(self, i):
        """What an event point does: [(flags on, flags off, script)] (00/F22D)."""
        return self._list('triggers', 256, 0x97460, self.table('npc_places')[0], i)[0]

    # -- maps -------------------------------------------------------------------------------------
    def map_info(self, m): return self.fields('maps', m)

    def places(self):
        """Names of places; the byte `name` of a map picks one, bit 7: none is shown (00/B8E3)."""
        if 'places' not in self._names:
            p, _n, count = self.table('place_names'); out = []
            for _ in range(count): e = self.b.index(0, p); out.append(self.small(self.b[p:e]).strip()); p = e + 1
            self._names['places'] = out
        return self._names['places']

    def place(self, m): n = self.map_info(m)['name']; return self.places()[n] if n < len(self.places()) else ''

    def treasures(self, m): return (self.map_info(m + 1)['first_treasure'] - self.map_info(m)['first_treasure']) & 0xFF if m + 1 < 384 else 0

    def points(self, m):
        """Chests, doors and events of a map (15/8500, five bytes): dictionaries with x, y, kind and what belongs to it. They end where those of the next map begin; many maps have none.
        The third byte tells: below FB a door to a map, FB to FD to a world, FE a chest, FF an event. The chests come first; their number is that of the map's first one and their place in the list (00/98D3 to 9908)."""
        base = self.table('map_triggers')[0]; a, end = (self.u(base + 2 * k) for k in (m, min(m + 1, 383))); out = []
        for k, p in enumerate(range(base + 0x300 + a, base + 0x300 + end, 5)):
            x, y, c, d, e = self.b[p:p + 5]; o = dict(x=x, y=y, raw=bytes(self.b[p:p + 5]))
            if c == 0xFE:
                o.update(kind='treasure', number=self.map_info(m)['first_treasure'] + k + 256 * (m > 255)); o.update({'item': e} if d & 0x80 else {'gil': (e & 0x7F) * (1000 if e & 0x80 else 10)})
                if d & 0x40: o['formation'] = (d & 0x1F) + 448 + (32 if m > 255 else 0)
            elif c == 0xFF: o.update(kind='event', event=d)
            elif c >= 0xFB: o.update(kind='door', world=c - 0xFB, to_x=d, to_y=e)
            else: o.update(kind='door', map=c + (m & 0x100), to_x=d & 0x3F, to_y=e, turn=d >> 6)
            out.append(o)
        return out

    def map_triggers(self, m, plain=False):
        """[(x, y, kind, what)] in words; plain: numbers in place of names."""
        out = []
        for o in self.points(m):
            if o['kind'] == 'treasure': what = ((str(o['item']) if plain else self.names('items')[o['item']]) if 'item' in o else '%d gil' % o['gil']) + (', guarded by formation %d' % o['formation'] if 'formation' in o else '')
            elif o['kind'] == 'event': what = o['event']
            else: what = '%s %d, %d' % ('map %d' % o['map'] if 'map' in o else ('overworld', 'underworld', 'moon', 'world 3')[o['world']], o['to_x'], o['to_y'])
            out.append((o['x'], o['y'], o['kind'], what))
        return out

    def world_points(self, w):
        """Doors and events of a world, five bytes each: x, y, map or FF, x with a direction in bits 6 and 7, y (00/9D95)."""
        base = self.table('world_triggers')[0]; p = base + 6 + self.u(base + 2 * w); stop = base + 6 + (self.u(base + 2 * w + 2) if w < 2 else 82 * 5); out = []                # 58, 17 and 7 points in every cartridge
        while p < stop:
            x, y, m, a, c = self.b[p:p + 5]; o = dict(x=x, y=y, raw=bytes(self.b[p:p + 5])); p += 5
            out.append({**o, 'kind': 'event', 'event': a} if m == 0xFF else {**o, 'kind': 'door', 'map': m + 256 * (w > 0), 'to_x': a & 0x3F, 'to_y': c, 'turn': a >> 6})
        return out

    def people(self, m):
        i = self.map_info(m); upper = 256 if m > 255 or i['other_people'] else 0; k = i['people'] + upper
        if k >= 384: return []
        p, out = 0x98300 + self.u(0x98000 + 2 * k), []
        while self.b[p]:
            n, x, y, how = self.b[p:p + 4]; out.append({'person': n + upper, 'x': x & 0x3F, 'y': y & 0x3F, 'walks': x >> 7, 'bits': x >> 6 & 1, 'how': how}); p += 4
        return out

    def layout_at(self, k): return 0xB8000 + self.u(0xB8000 + 2 * k) + (0x8000 if k > 255 else 0)

    def layout(self, k):
        """1,024 tiles of 32 x 32 (00/FEBA)."""
        p = self.layout_at(k); out = bytearray()
        while len(out) < 1024:
            c = self.b[p]; p += 1
            if c & 0x80: out += bytes([c & 0x7F]) * (self.b[p] + 1); p += 1
            else: out.append(c)
        return bytes(out[:1024]), p, len(out)

    # -- growth -----------------------------------------------------------------------------------
    GAINS = ('strength', 'agility', 'vitality', 'wisdom', 'will')

    def gains(self, v):
        """What a byte of growth adds to the statistics: bits 7 to 3 say to which, the low three how much, 7 takes one away (03/F02E)."""
        n = v & 7; return {k: -1 if n == 7 else n for i, k in enumerate(self.GAINS) if v << i & 0x80} if n else {}

    def first_level(self, member):
        """The level a member first joins with. Later ids of the same person go on in the same table."""
        places = [self.fields('growth', i)['place'] for i in range(self.table('growth')[2])]
        return min(r['level'] for r in (self.fields('members', i) for i in range(14)) if r['id'] <= len(places) and places[r['id'] - 1] == places[member])

    def growth(self, member):
        """([(level reached, gains, HP, MP, experience it takes)] up to level 70, [gains] of which every later level draws one) of member id `member` + 1 (03/EF06).
        From 71 on a level gives the HP and MP of level 70 and takes the same experience; HP and MP are raised by up to an eighth at random (03/F0CD). Golbez, id 21, has no table."""
        first = self.first_level(member); base = 0x78000 + self.fields('growth', member)['place'] - 0x8000; rows = []
        for level in range(first, 70): r = self.b[base + 5 * (level - 1):][:5]; rows.append((level + 1, self.gains(r[0]), r[1], r[2] & 0x1F, r[3] | r[4] << 8 | (r[2] >> 5) << 16))
        return rows, [self.gains(v) for v in self.b[base + 5 * 69:][:8]]

    def growth_ends(self):
        """{(start, end)} of the tables of growth: 5 bytes a level up to 69, then 8."""
        out = set()
        for m in range(self.table('growth')[2]): base = 0x78000 + self.fields('growth', m)['place'] - 0x8000; out.add((base + 5 * (self.first_level(m) - 1), base + 5 * 69 + 8))
        return out

    def learned(self, k):
        _p, r = self._lists(0x7C700, k); return [(r[i], r[i + 1]) for i in range(0, len(r) - 1, 2)]

    def starts_with(self, k):
        """Spells in list k when the game begins, before any level (15/C246): FF closes a list, and so does its 24th spell."""
        p = 0x7C8C0
        for _ in range(k + 1):
            out = []
            while len(out) < 24 and self.b[p] != 0xFF: out.append(self.b[p]); p += 1
            p += len(out) < 24
        return out


def check(r):
    bad = 0

    def say(ok, text):
        nonlocal bad
        bad += not ok; print('ok  ' if ok else 'FAIL', text)
    at = sorted((r.monster_at(i), r.monster_bytes(i)[1], i) for i in range(224)); gaps = [(i, b - a - n) for (a, n, i), (b, _n, _i) in zip(at, at[1:]) if b not in (a, a + n)]
    say(len(gaps) < 3 and all(n == 1 for _i, n in gaps), '224 monster records follow each other, last ends at %#x; one byte that no flag announces in %s' % (at[-1][0] + at[-1][1], ' and '.join(str(i) for i, _n in gaps)))
    starts = sorted({r.script_at(i) for i in range(256)}); ends = {}
    for s in starts: ends[s] = r.script_bytes(s)[1]
    say(all(ends[a] <= b for a, b in zip(starts, starts[1:])), '%d event scripts, %d bytes between them, last ends at %#x' % (len(starts), sum(b - ends[a] for a, b in zip(starts, starts[1:])), ends[starts[-1]]))
    unknown = {x for s in starts for _p, c in r.script_bytes(s)[0] for x in [c[0]] if x >= 0xD0 and x != 0xEB and '%02X' % x not in r.commands()['commands']}; say(not unknown, 'commands without a name: %s' % ([hex(x) for x in unknown] or 'none'))
    for name, base, table, n in (('event points', 0x97460, 'triggers', 256), ('people', 0x99C00, 'npc_talk', 512)):
        t = sorted({r.fields(table, i)['place'] for i in range(n)}); rest = [len(r.conditional(base, a, b)[1]) for a, b in zip(t, t[1:])]; say(n == 512 or not any(rest), '%d lists of conditions for %s, %d messages behind them' % (len(t), name, sum(rest)))
    t = sorted({r.message_at(i) for i in range(512)}); e = {p: r.words(p)[1] for p in t}; say(all(e[a] == b for a, b in zip(t, t[1:])), '%d messages, last ends at %#x' % (len(t), e[t[-1]]))
    t = sorted({r.message_at(i, 3) for i in range(256)}); e = {p: r.words(p)[1] for p in t}; say(all(e[a] == b for a, b in zip(t, t[1:])), '%d messages of the third bank, last ends at %#x' % (len(t), e[t[-1]]))
    n = sum(len(r.map_messages(m)) for m in range(384)); say(n > 0, '%d messages of maps' % n)
    for table in ('battle_messages', 'battle_lines', 'status_names'):
        at, _n, count = r.table(table); base = (at & ~0x7FFF) - 0x8000; t = sorted({base + r.fields(table, i)['place'] for i in range(count)}); e = {p: r.words(p)[1] for p in t}
        say(t[0] >= at + 2 * count and all(e[a] <= b for a, b in zip(t, t[1:])), '%s: %d texts, %d bytes between them, last ends at %#x' % (table, len(t), sum(b - e[a] for a, b in zip(t, t[1:])), e[t[-1]]))
    text = ''.join(r.message(i) for i in range(512)) + ''.join(r.message(i, 3) for i in range(256)) + ''.join(s for m in range(384) for s in r.map_messages(m)); left = set(re.findall('<[0-9a-f]{2}>', text))
    say(not left, 'codes without a letter: %s' % (sorted(left) or 'none'))
    t = sorted(r.growth_ends()); say(len(t) == 13 and t[0][0] == r.table('growth')[0] + 40 and all(x[1] == y[0] for x, y in zip(t, t[1:])), '%d tables of growth follow their list and each other, last ends at %#x' % (len(t), t[-1][1]))
    P = [r.points(m) for m in range(384)]; chests = [[k for k, p in enumerate(x) if p['kind'] == 'treasure'] for x in P]; numbers = [p['number'] for x in P for p in x if p['kind'] == 'treasure']
    say(all(c == list(range(len(c))) and len(c) <= max(r.treasures(m), 0) for m, c in enumerate(chests)) and len(set(numbers)) == len(numbers), '%d points of maps, %d of them chests, first in every list, no number twice; %d maps have none' % (sum(map(len, P)), len(numbers), sum(not x for x in P)))
    ends = {}
    for k in range(384): p = r.layout_at(k); ends[p] = r.layout(k)[1:]
    t = sorted(ends); over = sum(ends[p][1] > 1024 for p in t); say(all(ends[a][0] <= b for a, b in zip(t, t[1:])), '%d layouts of 32 x 32, last ends at %#x; %d write a little too much, %d bytes between them' % (len(t), ends[t[-1]][0], over, sum(b - ends[a][0] for a, b in zip(t, t[1:]))))
    return bad


def beside(r, o):
    """What differs in another cartridge: rows and fields of every table, monsters, scripts and maps in words."""
    pointers = {'map_messages', 'messages', 'messages_3', 'scripts', 'triggers', 'npc_talk', 'npc_places', 'map_triggers', 'world_triggers', 'layouts', 'monster_records', 'place_names', 'status_names', 'battle_messages', 'battle_lines', 'growth'}
    for t, spec in r.tables.items():
        if t in pointers: continue
        rows = [i for i in range(spec['count']) if r.row(t, i) != o.row(t, i)]; f = {}
        for i in rows if spec.get('fields') else ():
            x, y = r.fields(t, i), o.fields(t, i)
            for k in x:
                if x[k] != y[k]: f.setdefault(k, []).append('%d: %d>%d' % (i, x[k], y[k]))
        if rows: print('%-26s %3d of %d differ' % (t, len(rows), spec['count'])); [print('    %-12s %3d  %s' % (k, len(v), ', '.join(v[:12]) + (' ...' if len(v) > 12 else ''))) for k, v in f.items()]
    f = {}
    for i in range(224):
        x, y = r.monster(i), o.monster(i)
        for k in x:
            if k != 'name' and x[k] != y[k]: f.setdefault(k, []).append('%d: %s>%s' % (i, x[k], y[k]))
    print('monsters'); [print('    %-14s %3d  %s' % (k, len(v), ', '.join(v[:8]) + (' ...' if len(v) > 8 else ''))) for k, v in f.items()]
    steps = lambda q, i: [raw[:1] if raw[0] in (0xEE, 0xEF, 0xF0, 0xF1, 0xF6, 0xF8) else raw for _p, raw in q.script_bytes(q.script_at(i))[0]]
    print('event scripts that do something else (which message is said left out):', [i for i in range(256) if steps(r, i) != steps(o, i)])
    print('maps whose doors, chests or events differ:', [m for m in range(384) if r.map_triggers(m, True) != o.map_triggers(m, True)]); print('maps whose people differ:', [m for m in range(384) if r.people(m) != o.people(m)])
    print('maps whose squares differ:', [m for m in range(384) if r.layout(m)[0] != o.layout(m)[0]])


def beside_phone(r, path):
    sys.path.insert(0, HERE); import ff4_phone
    a = ff4_phone.open_file(path)[0][1]; P = ff4_phone.monsters(a)[0]
    for key in ('hp', 'exp', 'gil', 'level'):
        d = [(r.monster(i)['name'], r.monster(i)[key], P[i][key]) for i in range(224) if r.monster(i)[key] != P[i][key]]; print(key, len(d), 'of 224 differ:', d[:60])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('rom')
    for a in ('check', 'tables'): ap.add_argument('--' + a, action='store_true')
    ap.add_argument('--table'); ap.add_argument('--names', choices=KINDS); ap.add_argument('--phone'); ap.add_argument('--beside', metavar='ROM')
    for a in ('row', 'monster', 'script', 'map', 'text', 'map-text'): ap.add_argument('--' + a, type=int)
    q = ap.parse_args(); r = Rom(q.rom)
    if q.check: return check(r)
    if q.tables: [print('%-26s %#07x %3d x %-4d %s' % (n, *r.table(n), t.get('read_at', ''))) for n, t in r.tables.items()]
    if q.table:
        for i in range(r.table(q.table)[2]) if q.row is None else [q.row]: print(i, r.fields(q.table, i) or r.small(r.row(q.table, i)))
    if q.names: [print(i, n) for i, n in enumerate(r.names(q.names))]
    if q.monster is not None:
        m = r.monster(q.monster)
        for k, v in m.items(): print('%-15s %s' % (k, r.bits('race', v) if k == 'race' else r.bits({'attack_element': 'element', 'resists': 'resistance', 'weak': 'weakness'}[k], v) if k in ('attack_element', 'resists', 'weak') else r.bits('status', v) if k in ('attack_status', 'immune') else ', '.join(r.names('items')[x] for x in v) if k == 'drops' else v))
        for label, k in (('turn', m['scripts']), ('answers', m['reactions'])):
            if k is not None:
                for c, s in r.scripts(k): print('%s, %s: %s' % (label, ' and '.join(c) or 'always', ' / '.join(s)))
    if q.script is not None: print('\n'.join(r.script(q.script)))
    if q.text is not None: print(r.message(q.text))
    if q.map_text is not None: [print('%d: %s' % x) for x in enumerate(r.map_messages(q.map_text))]
    if q.map is not None: print(r.map_info(q.map)); [print(*x) for x in r.map_triggers(q.map)]; [print(x) for x in r.people(q.map)]
    if q.phone: beside_phone(r, q.phone)
    if q.beside: beside(r, Rom(q.beside))
    return 0


if __name__ == '__main__':
    try: sys.exit(1 if main() else 0)
    except BrokenPipeError: sys.exit(0)
