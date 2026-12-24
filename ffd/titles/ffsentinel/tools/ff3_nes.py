#!/usr/bin/env python3
"""Final Fantasy III for the Famicom (Japan): the cartridge file, its texts and names, and the first table.

  python3 -B tools/ff3_nes.py ROM.nes --check                 # what is read whole, with counts
  python3 -B tools/ff3_nes.py ROM.nes --text 0 8              # texts by number
  python3 -B tools/ff3_nes.py ROM.nes --names monsters        # a list of names: story, system, people, items, attacks, monsters, summons, battle
  python3 -B tools/ff3_nes.py ROM.nes --table monsters [--rows 0 9]   # a table in words: users, drops, exp_rows, exp, prices, chest_items, paces, figures, party_colours, job_battle, job_commands, first_uses, start, thing_spells, thing_hits, weapon_looks, formations, groups, numbers, encounters, world_regions, lower_regions, other_regions, rates, map_battles, map_rates, map_rows, monsters, sets, special_lists, equipment, spells, gil, jobs, levels, growth, capacity
  python3 -B tools/ff3_nes.py ROM.nes --person 0 31           # what a person of the first group of maps does when spoken to; --event N, --scene N likewise
  python3 -B tools/ff3_nes.py ROM.nes --font OUT.pgm          # the 256 tiles of the letters, 16 in a row
  python3 -B tools/ff3_nes.py ROM.nes --english ff3patch.zip --names items   # with the English of a fan translation beside: an .ips (also in a .zip) or a patched .nes

Reads the owner's file and writes nothing but what --font names. Places and the table of letters are in data/ff3_nes.json;
evidence and what is open: docs/games/ff3-nes.md.
"""
import argparse, json, os, struct, sys, zlib

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff3_nes.json'), encoding='utf-8') as f: BOOK = json.load(f)
LETTERS = {int(k, 16): v for k, v in BOOK['letters'].items()}
TRANSLATIONS = {k: v for k, v in BOOK['translations'].items() if k != '_'}
BANK = 0x2000                                                 # the mapper (MMC3) switches blocks of this size
FIRST, LAST = BOOK['with_a_number']
PICTURES = set(range(0x60, 0x76))                                # small pictures in front of names                           # codes from FIRST to LAST - 1 are followed by one byte


def patched(b, ips):
    """The bytes of a cartridge file with an IPS patch laid over them (in memory only)."""
    if ips[:5] != b'PATCH': raise ValueError('not an IPS patch')
    out = bytearray(b); p = 5
    while ips[p:p + 3] != b'EOF':
        at = int.from_bytes(ips[p:p + 3], 'big'); size = int.from_bytes(ips[p + 3:p + 5], 'big'); p += 5
        if size: data = ips[p:p + size]; p += size
        else: data = ips[p + 2:p + 3] * int.from_bytes(ips[p:p + 2], 'big'); p += 3
        if at + len(data) > len(out): out += bytes(at + len(data) - len(out))
        out[at:at + len(data)] = data
    return bytes(out)


def english(japanese, path):
    """A translated cartridge: a .nes file, or an .ips patch (also inside a .zip) laid over the Japanese file."""
    with open(path, 'rb') as f: b = f.read()
    if b[:2] == b'PK':
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(b)) as z: b = z.read(next(n for n in z.namelist() if n.lower().endswith('.ips')))
    if b[:5] == b'PATCH':
        with open(japanese, 'rb') as f: b = patched(f.read(), b)
    return Rom(data=b)


class Rom:
    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        b = data
        if b[:4] != b'NES\x1a': raise ValueError('not a cartridge file with an iNES header')
        self.head, self.b = b[:16], b[16:]
        self.mapper = b[6] >> 4 | b[7] & 0xF0; self.battery = bool(b[6] & 2); self.banks = len(self.b) // BANK
        crc = '%08x' % zlib.crc32(self.b); self.known = len(self.b) == BOOK['size'] and crc == BOOK['prg_crc32']
        self.fan = TRANSLATIONS.get(crc); self.letters = LETTERS; self.pairs = {}; self.pictures = PICTURES
        if self.fan:
            self.letters = {int(k, 16): v for k, v in self.fan['letters'].items()}; self.pictures = {c for a, z in self.fan['pictures'] for c in range(a, z)}
            q = self.fan.get('pairs')
            if q: self.pairs = {c: (self.b[int(q['first'], 16) + c], self.b[int(q['second'], 16) + c]) for c in range(q['from'], q['to'])}
        at = int(BOOK['strings']['at'], 16); self.base = at
        self.places = struct.unpack_from('<%dH' % BOOK['strings']['count'], self.b, at)

    def raw(self, i):
        """The bytes of text ``i`` up to its end mark, or None for a number that has no text."""
        if not self.places[i]: return None
        p = q = self.base + self.places[i]
        while self.b[q]: q += 2 if FIRST <= self.b[q] < LAST else 1
        return self.b[p:q]

    def end(self, i):
        """Where the text after ``i`` begins: the next place in the list, or the end of the seven banks of text."""
        later = [p for p in self.places if p > self.places[i]]
        return self.base + (min(later) if later else 7 * BANK)

    def words(self, s):
        out, i = [], 0
        while i < len(s):
            c = s[i]
            if FIRST <= c < LAST: out.append('<%02X %02X>' % (c, s[i + 1])); i += 2; continue
            if c in self.pairs: out.append(''.join(self.letters.get(x, '<%02X>' % x) for x in self.pairs[c]))      # two letters in one byte (3F:EF27 of that translation)
            else: out.append(self.letters.get(c) or (' / ' if c == 1 else '<%02X>' % c))
            i += 1
        return ''.join(out)

    def text(self, i): s = self.raw(i); return None if s is None else self.words(s)

    def english(self, other, i):
        """Text ``i`` of the fan translation ``other`` where it is not the Japanese text left in place, else None. A picture in front of a name is dropped."""
        mine, theirs = self.raw(i), other.raw(i)
        if theirs is None or theirs == mine: return None
        return other.words(theirs[1:] if theirs[:1] and theirs[0] in other.pictures else theirs).strip()

    def names(self, kind): a, b = BOOK['lists'][kind]; return [self.text(i) for i in range(a, b)]

    other = None                                              # a translated cartridge to take English from (``english``)

    def said(self, i):
        """Text ``i`` for a list: without the spaces that fill a name, and with the English of ``other`` beside it when there is one."""
        own = (self.text(i) or '').strip('　'); theirs = self.english(self.other, i) if self.other is not None else None
        return '%s (%s)' % (own, theirs) if theirs else own

    # -- tables ---------------------------------------------------------------------------------
    def count(self, table): return BOOK['tables'][table]['count']

    def row(self, table, i):
        """Row ``i`` of a table as {field: value}; a field of several bytes ('8u8') is a list."""
        m = BOOK['tables'][table]
        if not 0 <= i < m['count']: raise IndexError('%s has %d rows' % (table, m['count']))
        p = int(m['at'], 16) + m['size'] * i; out = {}
        for f in m['fields']:
            kind = f[1]
            if kind == 'u8': out[f[0]] = self.b[p]; p += 1
            elif kind == 'u16': out[f[0]] = self.b[p] | self.b[p + 1] << 8; p += 2
            elif kind == 'u24': out[f[0]] = int.from_bytes(self.b[p:p + 3], 'little'); p += 3
            elif kind == 'u24be': out[f[0]] = int.from_bytes(self.b[p:p + 3], 'big'); p += 3
            else: n = int(kind[:-2]); out[f[0]] = list(self.b[p:p + n]); p += n
        if p != int(m['at'], 16) + m['size'] * (i + 1): raise ValueError('%s: the fields are not the size of a row' % table)
        return out

    def monster(self, i): return self.row('monsters', i)

    def bits(self, kind, v): return [n for k, n in enumerate(BOOK[kind]) if v >> k & 1]

    def word(self, table, name, kind, v):
        if kind in ('elements', 'status', 'jobs'): return ', '.join(self.bits(kind, v)) or 'none'
        if kind == 'sets': return '%d (%d times, %d of 100, %d)' % (v, *self.row('sets', v).values())
        if kind == 'item': return [self.said(BOOK['lists']['items'][0] + x) for x in v]
        if kind == 'spells': return [self.spell_name(x) for x in v]
        if kind == 'monster': return [self.said(BOOK['lists']['monsters'][0] + x) for x in v if x != 0xFF]
        if kind == 'one_item': return '%d %s' % (v, self.said(BOOK['lists']['items'][0] + v))
        if kind == 'range': return ['%d to %d' % (x >> 4, x & 15) for x in v]
        if kind == 'groups': return '%d %s' % (v, self.word('groups', 'monsters', 'monster', self.row('groups', v)['monsters']))
        if kind == 'exp': return '%d (%d)' % (v, self.row('exp', v)['exp']) if v < self.count('exp') else str(v)
        return v

    def spell_name(self, i):
        a, b = BOOK['lists']['items'][0] + 200, BOOK['lists']['attacks']
        return self.said(a + i) if i < 56 else self.said(b[0] + i - 56) if i - 56 < b[1] - b[0] else 'spell %d' % i

    def name(self, table, i):
        if table in ('monsters', 'jobs'): return self.said(BOOK['lists'][table][0] + i)
        if table in ('equipment', 'prices'): return self.said(BOOK['lists']['items'][0] + i)
        if table in ('gil', 'capacity', 'exp_rows'): return self.said(BOOK['lists']['monsters'][0] + i) if i < self.count('monsters') else ''
        if table == 'spells': return self.spell_name(i)
        if table == 'growth': return '%s, level %d' % (self.said(BOOK['lists']['jobs'][0] + i // 98), i % 98 + 1)
        return ''


class Scripts:
    """What people and squares do: conditions that choose a scene, and the scenes (3C:9319, 3E:C72C, 3E:D219, 3B:A12B)."""
    def __init__(self, rom):
        self.r, self.b, self.k = rom, rom.b, BOOK['scripts']; self.base = int(self.k['people_lists'], 16)

    def _place(self, table, n):
        p = struct.unpack_from('<H', self.b, table + 2 * n)[0]; return self.base + p - 0x8000 if 0x8000 <= p < 0xC000 else None

    def _next(self, place):
        """Where the record after the one at ``place`` begins: the nearest place that any list of records or scenes names."""
        if not hasattr(self, '_all'):
            k = self.k; tables = [(int(k['people'][0], 16), 256), (int(k['people'][1], 16), 256), (int(k['actions'], 16), 256), (int(k['squares'], 16), 48), (int(k['craft'], 16), 16), (int(k['events'], 16), 128), (self.base, 256)]
            self._all = sorted({q for t, n in tables for i in range(n) for q in [self._place(t, i)] if q is not None})
        import bisect
        i = bisect.bisect_right(self._all, place); return self._all[i] if i < len(self._all) else place + 64

    def scene(self, n):
        """([(command, number or None)], where it ends) of scene ``n``; None for a number without a scene."""
        p = self._place(int(self.k['actions'], 16), n); out = []
        if p is None: return None, None
        while self.b[p] != 0xFF:
            c = self.b[p]
            if c == 0xFE or 0xE4 <= c < 0xFD: out.append((c, self.b[p + 1])); p += 2
            else: out.append((c, None)); p += 1
            if len(out) > 512: return None, None
        return out, p + 1

    def choices(self, place, lines=False):
        """A record of up to 64 bytes: [(flags that must be set, flags that must be clear, scene)], and for a person the numbers of their lines.

        A byte below 80 asks that a flag be clear, one from 80 on that flag (less 80) be set; FF ends the conditions and the scene follows (3C:9319).
        A person's record ends with a choice without conditions, and after it come the lines that command F0 shows (3C:92F3)."""
        rec = self.b[place:min(place + 64, self._next(place))]; out = []; i = 0; rest = []
        while i < len(rec) - 1:
            on, off = [], []
            while i < len(rec) - 1 and rec[i] != 0xFF: (on if rec[i] & 0x80 else off).append(rec[i] & 0x7F); i += 1
            if i >= len(rec) - 1: break                       # no end of the conditions inside the record: not a choice
            out.append((on, off, rec[i + 1])); i += 2
            if not on and not off: rest = list(rec[i:]); break
        return (out, rest) if lines else out

    def person(self, group, who):
        p = self._place(int(self.k['people'][1 if group else 0], 16), who); return None if p is None else self.choices(p, True)

    def shop(self, group, who):
        """(title, [items]) of the shop a person from E3 to FB keeps, or None: the record is the number of its title among the messages
        (7 weapons, 8 armour, 9 things, 10 magic) and up to eight items, ended by 0 when fewer (3D:AF1F, 3D:B220)."""
        p = self._place(int(self.k['people'][1 if group else 0], 16), who)
        if p is None or not 0xE3 <= who < 0xFC or not 7 <= self.b[p] <= 10: return None
        items = []
        for x in self.b[p + 1:p + 9]:
            if not x: break
            items.append(x)
        return self.b[p], items

    def songs(self, n):
        """[(flags set, flags clear, number)] of the choice of songs for a map whose header's byte 10 has its top bit; n is that byte's low three bits.
        Eight records at 58870 (entries 38 to 3F of the list at 58800) in the form of a person's choices; the number chosen becomes that of command F8
        (below 7D a song, 7F silence), which the program then does (3F:E8DB to 3F:E8F8)."""
        p = self._place(int(self.k['squares'], 16), 0x38 + n); return None if p is None else self.choices(p)

    def event(self, n):
        p = self._place(int(self.k['events'], 16), n); return None if p is None else self.choices(p)

    def words(self, command, number, group=0, lines=()):
        k, c = self.k, '%X' % command
        if command < 0xC0: who = 'figure %d' % (command >> 4)
        elif command < 0xD0: who = 'the party'
        if command < 0xD0:
            low = command & 15; table = k['of_a_figure'] if command < 0xC0 else k['of_the_party']
            return '%s %s' % (who, 'steps ' + k['ways'][low] if low < 4 else 'turns ' + k['ways'][low - 4] if low < 8 else table['%X' % low])
        if c in k['plain']: return k['plain'][c]
        what, kind = (k['with_a_number'][c], '') if isinstance(k['with_a_number'][c], str) else k['with_a_number'][c]
        if kind == 'item': return '%s %d %s' % (what, number, self.r.said(BOOK['lists']['items'][0] + number))
        if kind == 'hex': return '%s %02X' % (what, number)
        if kind == 'sound':                                       # 3B:B71C
            return ('sound effect %d' % (number - 0x80) if number >= 0x80 else 'song %d' % number if number < 0x7D else
                    ('the music fades out', 'the song before plays again', 'the music stops')[number - 0x7D])
        if kind == 'message': return '%s %d: %s' % (what, number, self.r.said(256 + number))
        if kind == 'line':
            line = lines[number] if number < len(lines) else None
            return '%s %d' % (what, number) + ('' if line is None else ' (text %d): %s' % ((768 if group else 512) + line, self.r.said((768 if group else 512) + line)))
        return ('%s %d' % (what, number)) if kind == '' and what != 'nothing' else what


def script_checks(r):
    s = Scripts(r); scenes = {n: s.scene(n) for n in range(256)}; have = {n: v for n, v in scenes.items() if v[0] is not None}
    starts = {s._place(int(s.k['actions'], 16), n) for n in have}; ends = {v[1] for v in have.values()}
    known = set(BOOK['scripts']['plain']) | set(BOOK['scripts']['with_a_number'])
    used = {'%X' % c for v in have.values() for c, _n in v[0] if c >= 0xD0}
    asked = [a for g in (0, 1) for w in range(256) for rec in [s.person(g, w)] if rec for _on, _off, a in rec[0] if a is not None]
    return [('scenes that end at their mark; the other %d numbers have none' % (256 - len(have)), len(have), len(have)),
            ('scenes that end where another begins', len(ends & starts), len(ends) - 1),
            ('commands from D0 on in the scenes that have a name here', len(used & known), len(used)),
            ('shops with one to eight goods; all but one sell what their sign says',
             *2 * (sum(1 <= len(items) <= 8 for g in (0, 1) for w in range(0xE3, 0xFC) for t, items in [s.shop(g, w) or (0, [])] if t),)),
            ('scenes that people choose and that exist', sum(a in have for a in asked), len(asked))]


def checks(r):
    """[(what, read, of)]"""
    n = BOOK['strings']['count']; have = [i for i in range(n) if r.places[i]]
    rising = sum(r.places[a] < r.places[b] for a, b in zip(have, have[1:]))
    exact = filler = 0; odd = []
    for i in have:
        s = r.raw(i); left = r.b[r.base + r.places[i] + len(s) + 1:r.end(i)]
        if not left: exact += 1
        elif not any(left) or left == b'\xff': filler += 1          # bytes after the end mark that no place names
        else: odd.append(i)
    unknown = sorted({c for i in have for k, c in enumerate(_codes(r.raw(i))) if c >= 0x28 and c not in LETTERS and '%02X' % c not in BOOK['pictures_in_text']})
    m = BOOK['tables']['monsters']; rows = [r.b[int(m['at'], 16) + 16 * i:][:16] for i in range(256)]
    T = BOOK['tables']; spans = sorted((int(v['at'], 16), int(v['at'], 16) + v['size'] * v['count'], k) for k, v in T.items()) + [(int(a, 16), int(b, 16), '') for a, b, _w in BOOK['unnamed']]
    spans.sort(); apart = sum(a[1] <= b[0] for a, b in zip(spans, spans[1:])); joined = sum(a[1] == b[0] for a, b in zip(spans, spans[1:]))
    mons = [r.row('monsters', i) for i in range(m['count'])]; ok = lambda rows, f, table: sum(x[f] < T[table]['count'] for x in rows)
    gear = [r.row('equipment', i) for i in range(T['equipment']['count'])]; magic = [r.row('spells', i) for i in range(T['spells']['count'])]
    lists = [x for i in range(T['special_lists']['count']) for x in r.row('special_lists', i)['spells']]
    more = [('tables and unnamed stretches that do not overlap; %d begin where another ends' % joined, apart + 1, len(spans)),
            ('sets that monsters name', sum(x[f] < T['sets']['count'] for x in mons for f in ('defence', 'attack', 'magic_defence')), 3 * len(mons)),
            ('lists of specials that monsters name', ok(mons, 'specials', 'special_lists'), len(mons)), ('specials in those lists that are spells of the table', sum(x < T['spells']['count'] for x in lists), len(lists)),
            ('rows of experience that monsters name', sum(r.row('exp_rows', i)['row'] < T['exp']['count'] for i in range(m['count'])), m['count']),
            ('rows of users that equipment and spells name', sum(x['users'] & 0x7F < T['users']['count'] for x in gear + magic), len(gear) + len(magic)),
            ('the highest job in any row of users is the last job', max(r.row('users', i)['jobs'] for i in range(64)).bit_length(), 22),
            ('monsters of the groups that are in the table', sum(x == 0xFF or x < m['count'] for i in range(256) for x in r.row('groups', i)['monsters']), 1024),
            ('numbers whose least is not above their most', sum(x >> 4 <= x & 15 for i in range(64) for x in r.row('numbers', i)['of_each']), 256),
            ('formations with a kind of monster that has a number; the others are empty', *2 * (sum(any(k != 0xFF and n for k, n in zip(r.row('groups', f['group'])['monsters'], r.row('numbers', f['numbers'] & 63)['of_each'])) for f in (r.row('formations', i) for i in range(512))),)),
            ('levels whose experience rises', sum(r.row('levels', i)['exp'] < r.row('levels', i + 1)['exp'] for i in range(97)), 97)]
    return more + script_checks(r) + [('numbers of the list with a text; the other %d are empty' % (n - len(have)), len(have), len(have)), ('places that rise', rising + 1, len(have)),
            ('texts that end where the next begins', exact, len(have)), ('texts followed by bytes that no place names', filler, len(have) - exact),
            ('letters without a reading', len(unknown), 0), ('monsters with a name and a row that is not empty', sum(any(rows[i]) and bool(r.text(BOOK['lists']['monsters'][0] + i)) for i in range(m['count'])), m['count']),
            ('rows after the last monster that are empty', sum(not any(x) for x in rows[m['count']:]), 256 - m['count'])]


def _codes(s):
    i = 0
    while i < len(s):
        yield s[i]; i += 2 if FIRST <= s[i] < LAST else 1


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom')
    a.add_argument('--check', action='store_true'); a.add_argument('--text', nargs=2, type=int, metavar=('FIRST', 'LAST'))
    a.add_argument('--names', choices=sorted(BOOK['lists'])); a.add_argument('--monsters', action='store_true'); a.add_argument('--table', metavar='NAME'); a.add_argument('--rows', nargs=2, type=int, metavar=('FIRST', 'LAST')); a.add_argument('--font', metavar='OUT.pgm'); a.add_argument('--english', metavar='FAN', help='a translated .nes, or an .ips patch (also in a .zip) for the Japanese file'); a.add_argument('--scene', type=int); a.add_argument('--person', nargs=2, type=int, metavar=('GROUP', 'WHO')); a.add_argument('--event', type=int)
    a = a.parse_args(); r = Rom(a.rom)
    print('mapper %d, %d banks of 8 KiB, %s; %s' % (r.mapper, r.banks, 'battery' if r.battery else 'no battery', 'the Japanese cartridge' if r.known else 'not the known Japanese cartridge'))
    if a.english: r.other = english(a.rom, a.english)
    if a.check:
        for what, read, of in checks(r): print('%s  %d of %d  %s' % ('ok  ' if read == of else 'open', read, of, what))
    if a.text:
        for i in range(a.text[0], a.text[1] + 1): print(i, r.text(i))
    if a.names:
        fan = r.other; first = BOOK['lists'][a.names][0]
        for i, name in enumerate(r.names(a.names)): print(i, name, '' if fan is None else '| %s' % (r.english(fan, first + i) or '-'))
    if a.monsters: a.table = 'monsters'
    if a.table:
        m = BOOK['tables'][a.table]; print(m['note']); first, last = a.rows or (0, m['count'] - 1)
        for i in range(first, min(last, m['count'] - 1) + 1):
            row = r.row(a.table, i); print('%4d %s  %s' % (i, (r.name(a.table, i) or '').strip('　'), '  '.join('%s %s' % (f[0], r.word(a.table, f[0], f[2] if len(f) > 2 else '', row[f[0]])) for f in m['fields'])))
    S = Scripts(r)
    def show(scene, group=0, lines=()):
        got = S.scene(scene)[0]
        for c, n in got or []: print('      %02X%s  %s' % (c, '' if n is None else ' %02X' % n, S.words(c, n, group, lines)))
    if a.scene is not None: show(a.scene)
    if a.person and S.shop(*a.person):
        title, items = S.shop(*a.person); print('  shop: %s' % r.said(256 + title))
        for x in items: print('      %3d %s, %d gil' % (x, r.said(BOOK['lists']['items'][0] + x), r.row('prices', x)['gil']))
    elif a.person or a.event is not None:
        group = a.person[0] if a.person else 0; rec = S.person(*a.person) if a.person else (S.event(a.event), [])
        for on, off, scene in rec[0]:
            print('  when %s: scene %s' % (' and '.join(['flag %d is set' % f for f in on] + ['flag %d is clear' % f for f in off]) or 'nothing else fits', scene))
            if scene is not None: show(scene, group, rec[1])
    if a.font:
        f = BOOK['font']; at = int(f['at'], 16); rows = [bytearray(128) for _ in range(8 * f['tiles'] // 16)]
        for t in range(f['tiles']):
            for y in range(8):
                lo, hi = r.b[at + 16 * t + y], r.b[at + 16 * t + 8 + y]
                for x in range(8): rows[t // 16 * 8 + y][t % 16 * 8 + x] = 85 * ((lo >> 7 - x & 1) | (hi >> 7 - x & 1) << 1)
        with open(a.font, 'wb') as out: out.write(b'P5 128 %d 255\n' % len(rows) + b''.join(rows))
    return 0


if __name__ == '__main__': sys.exit(main())
