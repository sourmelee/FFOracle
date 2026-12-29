#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the menus: their 17 programs, the 206 parts of their file, and every table in them.

  python3 -B tools/ff8_menu.py DISC --check                 every part, text, page and table reads to its end
  python3 -B tools/ff8_menu.py DISC --list                  the parts of the menus' file
  python3 -B tools/ff8_menu.py DISC --texts 88              the texts of a part (0, 1, 2 hold sixteen lists)
  python3 -B tools/ff8_menu.py DISC --shops|--prices|--weapons|--refine|--uses|--tests|--places|--tricks|--pages [N]|--start
  python3 -B tools/ff8_menu.py DISC --pictures OUT          every picture as a PNG (not for the repository)

DISC as in ff8_psx.py. The main program keeps a list of 19 names with the place each is loaded to (80053C58): `menumain.ovl` to `menutest.ovl` are `root/4` to `root/20` in that order, `mngrp.bin` is
`root/21`, `init.out` is `root/22`. The 206 parts of `mngrp.bin` stand at 80053D08 (place + 1, bytes; FFFFFFFF: none) and fill it to the byte. Tables inside the programs carry their old file names too: a
routine (801F1D2C) is given a name and a place, and does nothing with them any more but tell us what is where.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
import ff8_tables as T

FILES, PARTS, NAMED = 0x80053C58, 0x80053D08, 0x801F1D2C
LINKS = 128                                                                        # a link counts in 128: 20h to 9Fh
REFINE = {0: (188, 196), 1: (189, 197), 2: (190, 198), 3: (191, 199), 4: (192, 200)}  # list of the ability (byte 5): its rows and its texts | 801E8840 of menuext.ovl
FROM_TO = {0: ('item', 'magic'), 1: ('item', 'item'), 2: ('magic', 'magic'), 3: ('item', 'item'), 4: ('card', 'item')}
TESTS, FIRST_TEST, PAGES, PAGE_TEXTS, CARDS = 30, 96, 127, 128, 48
#: portraits, 32 by 48 dots in rows of eight, by the order of characters and GFs (part 9; part 10 the sixteen GFs) | who is who by the pictures
PORTRAITS = {9: ('Squall', 'Zell', 'Irvine', 'Quistis', 'Rinoa', 'Selphie', 'Seifer', 'Edea', 'Laguna', 'Kiros', 'Ward', None, 'Griever', 'Mog', 'Boko', 'Angelo'), 10: None}
#: what an item does in the menu, by the first byte of its row in `mitem.bin` | the rows and the items' names agree (`--uses`)
USES = {0: 'gives a character HP', 1: 'raises a fallen character', 3: 'gives a GF HP', 4: 'raises a fallen GF', 6: 'rest: HP and statuses of all', 7: 'for battle', 8: 'bullets', 9: 'a magazine: pages {a} to {b}', 10: 'nothing here',
        11: 'renames a GF', 12: 'renames the dog', 13: "renames the chocobo", 14: 'begins battle {ab}', 15: 'calls a GF', 16: 'a GF likes it: {gf}, {b}', 17: 'teaches a GF the ability {ability}', 18: 'makes a GF forget an ability',
        19: 'teaches Blue Magic {a}', 20: 'raises a number for good: +{a}, bits {b}', 21: 'heals the statuses {b}'}
TARGETS = {1: 'works in the menu', 2: 'on a character', 4: 'on a GF', 8: 'on all', 16: 'on characters and GFs', 32: 'also on the fallen', 64: "Quistis's", 128: "a GF's liking"}       # bits of the second byte, but for magazines | MEDIUM: from the rows


def texts_of(b, at, words):
    """A list of texts: how many, a place for each (0: none), the texts. Returns ([text or None], the place behind the last)."""
    n = struct.unpack_from('<H', b, at)[0]; places = struct.unpack_from('<%dH' % n, b, at + 2); out = []; end = at + 2 + 2 * n
    for p in places:
        if not p: out.append(None); continue
        out.append(X.letters(b[at + p:], words)); end = max(end, b.index(b'\0', at + p) + 1)
    return out, end


class Menus:
    def __init__(self, disc):
        self.disc = disc; self.words = disc.words; self.p = p = disc.program(); word = lambda at, form: struct.unpack_from(form, p, at - 0x80010000); self.files = []
        for i in range(19): place, name = word(FILES + 8 * i, '<2I'); a = name - 0x80010000; self.files.append((p[a:p.index(b'\0', a)].decode('ascii'), place & ~255, 'root/%d' % (4 + i)))
        self.b = disc.read('root/21'); self.parts = [None if at == 0xFFFFFFFF else (at - 1, size) for at, size in (word(PARTS + 8 * i, '<2I') for i in range(206))]
        self.programs = {name.partition('.')[0]: (disc.read(root), at) for name, at, root in self.files if name.endswith('.ovl')}; self.named = self._named()

    def _named(self):
        """{name of a table: [(menu program, its place in the program)]}, from the calls of 801F1D2C."""
        out = collections.defaultdict(list)
        for menu, (b, base) in self.programs.items():
            for a in range(0, len(b) - 3, 4):
                w = struct.unpack_from('<I', b, a)[0]
                if w >> 26 != 3 or (0x80000000 | (w & 0x3FFFFFF) << 2) != NAMED: continue
                r = {0: 0}
                for q in list(range(max(0, a - 32), a, 4)) + [a + 4]:
                    x = struct.unpack_from('<I', b, q)[0]; op, rs, rt, im = x >> 26, x >> 21 & 31, x >> 16 & 31, x & 0xFFFF
                    if op == 15: r[rt] = im << 16
                    elif op == 9 and rs in r: r[rt] = r[rs] + im - (im >> 15 << 16) & 0xFFFFFFFF
                s, at = r.get(5, 0) - base, r.get(6, 0) - base
                if 0 <= s < len(b) and 0 <= at < len(b):
                    name = b[s:b.index(b'\0', s)].decode('ascii')
                    if (menu, at) not in out[name]: out[name].append((menu, at))
        return dict(out)

    def table(self, name, size=None):
        menu, at = self.named[name][0]; b = self.programs[menu][0]; return b[at:at + size] if size else b[at:]

    def part(self, n): at, size = self.parts[n]; return self.b[at:at + size]

    def kind(self, n):
        if self.parts[n] is None: return 'none'
        b = self.part(n)
        if b[:4] == b'\x10\0\0\0' and struct.unpack_from('<I', b, 4)[0] in (8, 9): return 'picture'
        if n in (0, 1, 2): return 'lists of texts'
        if n == PAGES or PAGE_TEXTS <= n < PAGE_TEXTS + 6: return 'pages of Information'
        if any(n == rows for rows, _t in REFINE.values()): return 'refining'
        if any(n == texts for _r, texts in REFINE.values()): return 'texts of refining'
        if FIRST_TEST <= n < FIRST_TEST + 31: return 'SeeD test'
        try: texts, end = texts_of(b, 0, self.words)
        except (struct.error, ValueError): return 'open'
        many = struct.unpack_from('<H', b)[0]; places = [p for p in struct.unpack_from('<%dH' % many, b, 2) if p]
        return 'texts' if places and places[0] == 2 + 2 * many and places == sorted(places) and len(b.rstrip(b'\0')) <= end else 'open'

    def lists(self, n):
        """Parts 0, 1 and 2: {which of sixteen: its texts}; each list is one menu's, the same number in all three."""
        b = self.part(n); return {k: texts_of(b, at, self.words)[0] for k, at in enumerate(struct.unpack_from('<16H', b, 2)) if at}

    def texts(self, n): return texts_of(self.part(n), 0, self.words)[0]

    # ------------------------------------------------------------ tables
    def places(self):
        """The 251 names of places (`areames.dc1`); command 133h of a field and part 18 of the world's file say which."""
        return texts_of(self.table('areames.dc1'), 0, self.words)[0]

    @staticmethod
    def places_named(field):
        """The numbers of places a field's scripts name with command 133h; it puts the number just before it at 8007737C (800B6448), the menu and the save show that name (801F6324)."""
        import ff8_field as F
        w = [F.decode(x) for x in field.script.words] if field.script is not None else []; return list(dict.fromkeys(w[i - 1][1] for i in range(1, len(w)) if w[i][0] == 0x133 and w[i - 1][0] == 7))

    def field_places(self):
        """{field of the disc: numbers of the places it names}."""
        import ff8_field as F
        return {f.number: named for f in F.fields(self.disc) if not f.empty for named in [self.places_named(f)] if named}

    def cards(self):
        """The 110 cards: [(name, part, column, row)]; ten parts from 48 on hold eleven each, 64 by 64 dots in rows of four, the back of a card in the twelfth place. The names are those of Card Mod's texts."""
        return [(text.partition(' Card:')[0].partition(':')[0], CARDS + i // 11, i % 11 % 4, i % 11 // 4) for i, (text, *_r) in enumerate(self.refine(4))]

    def shops(self):
        """20 shops of 16: [(item, shown without Familiar)]. The program shows an item when its mark + 256 with Familiar is above 128 (801E6C3C draws a number of chance and does not use it)."""
        b = self.table('shop.bin', 640); return [[(b[32 * s + 2 * i], b[32 * s + 2 * i + 1] > 128) for i in range(16) if b[32 * s + 2 * i]] for s in range(20)]

    def shop_names(self):
        """The names of the shops by number: 0 to 19 as `shops`, 32 to 47 those that remodel weapons."""
        names = self.lists(2)[3]; return {k: names[2 + 2 * k] for k in range(48) if names[2 + 2 * k]}

    def prices(self):
        """[(word, factor)] of the 199 items; `buy` and `sell` make gil of them."""
        return [struct.unpack_from('<2H', self.table('price.bin', 796), 4 * i) for i in range(199)]

    @staticmethod
    def buy(price, haggle=False): return max(1, price * 15 // 2 if haggle else price * 10)                                        # 801E6ACC

    @staticmethod
    def sell(price, factor, sell_high=False): return max(1, price * (factor & 255) * 30 // 40 if sell_high else price * (factor & 255) * 10 // 20)

    def weapons(self):
        """What a weapon is made of: [(gil, [(item, how many)])] for the 33 rows of the kernel's weapons (`mwepon.bin`)."""
        b = self.table('mwepon.bin', 396); return [(b[12 * i + 3] * 10, [(b[12 * i + 4 + 2 * k], b[12 * i + 5 + 2 * k]) for k in range(4) if b[12 * i + 4 + 2 * k]]) for i in range(33)]

    def uses(self):
        """[(kind, targets, a, b)] of the 199 items (`mitem.bin`)."""
        b = self.table('mitem.bin', 796); return [tuple(b[4 * i:4 * i + 4]) for i in range(199)]

    def magic_uses(self): b = self.table('mmagic.bin', 228); return [tuple(b[4 * i:4 * i + 4]) for i in range(57)]

    def refine(self, k):
        """Rows of a list: [(text, given, level of the GF, from, how many, to)]; a card counts from 0 here."""
        rows, texts = (self.part(n) for n in REFINE[k]); many = 1 + max(r['last'] for r in self.refiners() if r['list'] == k); out = []
        for i in range(many): at, given, level, a, need, b = struct.unpack_from('<2H4B', rows, 8 * i); out.append((X.letters(texts[at:], self.words), max(1, given), level, a, need, b))
        return out

    def refiners(self):
        """The abilities of the kernel that refine: [{'row', 'name', 'list', 'first', 'last'}]; bytes 5, 6 and 7 of `menu_abilities`."""
        return [{'row': i, 'name': r['name'], 'list': r['list'], 'first': r['first'], 'last': r['last']} for i, r in enumerate(T.Tables(self.disc).rows('menu_abilities')) if r['list'] in REFINE]

    def tests(self):
        """30 tests of ten questions: [[(text, whether Yes is right)]]. The first byte of a question is the place of the hand that is right (801E5D18, compared in 801E5D74): 0 Yes, 1 No."""
        out = []
        for n in range(TESTS):
            b = self.part(FIRST_TEST + n); many = struct.unpack_from('<H', b)[0]; out.append([(X.letters(b[p + 1:], self.words), b[p] == 0) for p in struct.unpack_from('<%dH' % many, b, 2)])
        return out

    def tricks(self):
        """The dog's eight: [(name, what it does, points to learn it)] (`pet_exp.bin`, `pet_exp.msg`)."""
        b, t = self.table('pet_exp.bin', 64), self.table('pet_exp.msg'); return [(X.letters(t[n:], self.words), X.letters(t[h:], self.words), points) for n, h, points, _0 in struct.iter_unpack('<4H', b)]

    def pages(self):
        """Information: 425 pages [{'title', 'text', 'above', 'next', 'before', 'links'}]. Part 127: how many, then for each the part (128 on) in the high half and the place in the low; a page: four numbers (the page
        above, the next and the one before in a row of pages, its bytes with this head) with FFFFh for none, its title, its text; code 0B xx yy leads to page (xx - 20h) * 128 + yy - 20h."""
        b = self.part(PAGES); many = struct.unpack_from('<I', b)[0]; out = []; none = lambda v: None if v == 0xFFFF else v
        for w in struct.unpack_from('<%dI' % many, b, 4):
            t = self.part(PAGE_TEXTS + (w >> 16)); at = w & 0xFFFF; above, after, before, size = struct.unpack_from('<4H', t, at); at += 8; e = t.index(b'\0', at); z = t.index(b'\0', e + 1); raw = t[e + 1:z]
            links = [(raw[i + 1] - 0x20) * LINKS + raw[i + 2] - 0x20 for i in range(len(raw) - 2) if raw[i] == 0x0B]
            words = [X.letters(raw[i + 3:raw.index(b'\2', i + 3) if b'\2' in raw[i + 3:] else len(raw)] + b'\0', self.words) for i in range(len(raw) - 2) if raw[i] == 0x0B]
            out.append({'title': X.letters(t[at:], self.words), 'text': X.letters(raw + b'\0', self.words), 'above': none(above), 'next': none(after), 'before': none(before), 'links': links, 'words': words, 'size': size, 'took': z + 1 - at + 8})
        return out

    def start(self):
        """What a new game begins with (`init.out`, 2,812 bytes, copied to 800773C8): {'gfs': 16 records of 68 bytes with their names, 'characters': 8 of 152, 'shops': 20 of 20 (what stands in each shop: 16 marks), 'rest'}."""
        b = self.disc.read('root/22'); cut = lambda at, size, many: [b[at + size * i:at + size * i + size] for i in range(many)]
        return {'gfs': [{'name': X.letters(r[:12], self.words), 'record': r} for r in cut(0, 68, 16)], 'characters': cut(1088, 152, 8), 'shops': cut(2304, 20, 20), 'rest': b[2704:]}

    def picture(self, n, row=0):
        """(width, height, RGBA) of a picture with one of its rows of colours."""
        b = self.part(n); kind, size, _x, _y, cw, ch = struct.unpack_from('<4xII4H', b); q = 8 + size; _s, _x, _y, w, h = struct.unpack_from('<I4H', b, q); many = 256 if kind == 9 else 16; dots = b[q + 12:q + 12 + 2 * w * h]
        if kind == 8: dots = bytes(v for d in dots for v in (d & 15, d >> 4))
        colours = [bytes(((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31, 255 if c else 0)) for c in struct.unpack_from('<%dH' % many, b, 20 + 2 * many * row)]
        return w * (2 if kind == 9 else 4), h, b''.join(colours[d] for d in dots)

    def picture_rows(self, n): b = self.part(n); kind, _s, _x, _y, cw, ch = struct.unpack_from('<4xII4H', b); return cw * ch // (256 if kind == 9 else 16)


def used(kind, targets, a, b, abilities=(), gfs=()):
    """A row of `mitem.bin` in words."""
    said = USES.get(kind, 'kind %d' % kind).format(a=a, b=b, ab=a | b << 8, ability=abilities[a] if a < len(abilities) else a, gf=gfs[a] if a < len(gfs) else a)
    if kind in (0, 3): said += ': all' if a == 255 else ': %d' % (50 * a)
    if kind == 9: return said
    return said + (' (%s)' % ', '.join(w for bit, w in TARGETS.items() if targets & bit) if targets else '')


def check(disc):
    m = Menus(disc); bad = []; c = collections.Counter(); covered = 0
    for n, part in enumerate(m.parts):
        if part is None: c['no part'] += 1; continue
        if part[0] != covered: bad.append('part %d begins at %X, not %X' % (n, part[0], covered))
        covered = part[0] + part[1]; kind = m.kind(n); c[kind] += 1
        if kind == 'lists of texts':
            b = m.part(n); places = [p for p in struct.unpack_from('<16H', b, 2) if p]; ends = [texts_of(b, p, m.words)[1] for p in places]; c['texts'] += sum(sum(t is not None for t in l) for l in m.lists(n).values())
            if any(not 0 <= q - e < 4 for e, q in zip(ends, places[1:])) or len(b.rstrip(b'\0')) > ends[-1]: bad.append('part %d: its lists do not follow one another' % n)
        elif kind in ('texts', 'SeeD test'): c['texts'] += sum(t is not None for t in m.texts(n))
        elif kind == 'picture':
            b = m.part(n); size = struct.unpack_from('<I', b, 8)[0]; s2, _x, _y, w, h = struct.unpack_from('<I4H', b, 8 + size); c['rows of colours'] += m.picture_rows(n)
            if s2 != 12 + 2 * w * h or any(b[8 + size + s2:]): bad.append('part %d: more than a picture' % n)
    if covered != len(m.b): bad.append('the parts end at %X of %X' % (covered, len(m.b)))
    for k in REFINE:
        rows = m.refine(k); covered = [i for r in m.refiners() if r['list'] == k for i in range(r['first'], r['last'] + 1)]; c['refining: rows'] += len(rows)
        if sorted(covered) != list(range(len(rows))) or len(m.part(REFINE[k][0]).rstrip(b'\0')) > 8 * len(rows): bad.append('refining %d: the abilities do not cover its rows once' % k)
        for text, given, _l, _a, need, _b in rows: c['refining: the text says the same numbers'] += '\n%d will refine' % need in text and 'into %d ' % given in text
    pages = m.pages(); c['pages'] = len(pages); c['links'] = sum(len(p['links']) for p in pages)
    for i, p in enumerate(pages):
        if any(v is not None and v >= len(pages) for v in (p['above'], p['next'], p['before'], *p['links'])) or p['next'] is not None and pages[p['next']]['before'] != i or p['size'] != p['took']: bad.append('page %d' % i)
        c['links whose words are in the title they lead to'] += sum(w.strip()[:6] in pages[v]['title'] for v, w in zip(p['links'], p['words']) if v < len(pages))
    tests = m.tests(); c['questions'] = sum(map(len, tests)); c['Yes is right'] = sum(yes for t in tests for _q, yes in t)
    if any(len(t) != 10 for t in tests) or any(b[p] > 1 for b in [m.part(FIRST_TEST + n) for n in range(TESTS)] for p in struct.unpack_from('<10H', b, 2)): bad.append('the SeeD tests')
    c['places'] = len(m.places()); c['shops'] = len(m.shops()); c['kinds of use'] = len({u[0] for u in m.uses()}); c['menu programs'] = len(m.programs); c['named tables'] = len(m.named)
    for name, where in m.named.items():                                               # a table that stands in more than one program is the same in each
        size = {'mitem.bin': 796, 'mwepon.bin': 396, 'mmag.bin': 0x1254}.get(name)
        if size and len({m.programs[menu][0][at:at + size] for menu, at in where}) > 1: bad.append('%s differs between programs' % name)
    if {u[0] for u in m.uses()} != set(USES): bad.append('kinds of use')
    return m, c, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc')
    for o in ('check', 'list', 'shops', 'prices', 'weapons', 'refine', 'uses', 'tests', 'places', 'tricks', 'start'): ap.add_argument('--' + o, action='store_true')
    ap.add_argument('--texts', type=int); ap.add_argument('--pages', type=int, nargs='?', const=-1); ap.add_argument('--pictures'); a = ap.parse_args(); disc = X.Disc(a.disc)
    if a.check:
        _m, c, bad = check(disc); print('ok' if not bad else 'NOT ok', dict(c)); [print('  ' + x) for x in bad[:20]]; sys.exit(bool(bad))
    m = Menus(disc); t = T.Tables(disc); items = [r['name'] for r in t.rows('items')] + [r['name'] for r in t.rows('other_items')]; magic = [r['name'] for r in t.rows('magic')]
    if a.list:
        for name, at, root in m.files: print('%-14s %-8s %s' % (name, root, 'loaded at %X' % at if at else ''))
        for name, where in m.named.items(): print('%-14s %s' % (name, ', '.join('%s +%X' % w for w in where)))
        for n, p in enumerate(m.parts): print('%3d %s' % (n, '-' if p is None else '%6X %6X %s' % (*p, m.kind(n))))
    if a.texts is not None:
        for k, texts in (m.lists(a.texts) if a.texts < 3 else {'': m.texts(a.texts)}).items():
            for i, s in enumerate(texts): s and print('%s%3d  %s' % ('list %2d ' % k if k != '' else '', i, s.replace('\n', ' / ')))
    if a.shops:
        for s, row in enumerate(m.shops()): print('%2d %-18s %s' % (s, m.shop_names()[s], ', '.join(items[i] + ('' if shown else ' (Familiar)') for i, shown in row)))
    if a.prices:
        for i, (price, factor) in enumerate(m.prices()): i and print('%3d %-18s buy %6d (Haggle %6d)  sell %6d (Sell-High %6d)' % (i, items[i], m.buy(price), m.buy(price, True), m.sell(price, factor), m.sell(price, factor, True)))
    if a.weapons:
        for row, (gil, parts) in zip(t.rows('weapons'), m.weapons()): print('%-16s %5d gil  %s' % (row['name'], gil, ', '.join('%d %s' % (n, items[i]) for i, n in parts)))
    if a.refine:
        for r in m.refiners(): [print('%-14s %s' % (r['name'], text.replace('\n', ' '))) for text, *_ in m.refine(r['list'])[r['first']:r['last'] + 1]]
    if a.uses:
        abilities = [r['name'] for part in ('junction_abilities', 'command_abilities', 'percent_abilities', 'character_abilities', 'party_abilities', 'gf_abilities', 'menu_abilities') for r in t.rows(part)]; gfs = [r['name'] for r in m.start()['gfs']]
        for i, u in enumerate(m.uses()): i and print('%3d %-18s %s' % (i, items[i], used(*u, abilities, gfs)))
        for i, u in enumerate(m.magic_uses()): u[0] and print('    %-18s %s' % (magic[i], ', '.join(w for bit, w in TARGETS.items() if u[0] & bit)))
    if a.tests:
        for n, test in enumerate(m.tests()): [print('test %2d  %-3s %s' % (n + 1, 'Yes' if yes else 'No', q.replace('\n', ' '))) for q, yes in test]
    if a.places: [print('%3d %s' % x) for x in enumerate(m.places())]
    if a.tricks: [print('%-34s %4d  %s' % (n, p, h.replace('\n', ' '))) for n, h, p in m.tricks()]
    if a.pages is not None:
        for i, p in enumerate(m.pages()):
            if a.pages in (-1, i): print('%3d above %-4s %s%s' % (i, p['above'], p['title'].strip(), '' if a.pages < 0 else '\n' + p['text'] + '\nlinks %s' % p['links']))
    if a.start:
        st = m.start(); word = lambda b, at: int.from_bytes(b[at:at + 4], 'little')
        for i, g in enumerate(st['gfs']): r = g['record']; print('GF %2d %-10s experience %6d, HP %5d, %s learns ability %d' % (i, g['name'], word(r, 12), int.from_bytes(r[18:20], 'little'), 'with the party,' if r[17] & 1 else 'not there,', r[64]))
        for i, r in enumerate(st['characters']):
            held = ', '.join('%d %s' % (r[17 + 2 * k], magic[r[16 + 2 * k]]) for k in range(32) if r[16 + 2 * k]); print('character %d: HP %d, experience %d, weapon %s, spells: %s' % (i, int.from_bytes(r[:2], 'little'), word(r, 4), t.rows('weapons')[r[9]]['name'], held or 'none'))
        print('party %s; the lion is called %s' % ([x for x in st['rest'][20:24] if x != 255], X.letters(st['rest'][28:40], m.words)))
    if a.pictures:
        import ff8_background
        os.makedirs(a.pictures, exist_ok=True)
        for n in range(206):
            if m.kind(n) == 'picture': [ff8_background.png(os.path.join(a.pictures, 'part%03d_%02d.png' % (n, row)), *m.picture(n, row)) for row in range(m.picture_rows(n))]


if __name__ == '__main__':
    try: main()
    except BrokenPipeError: os._exit(0)
