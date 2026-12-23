#!/usr/bin/env python3
"""Read the FF6 cartridges for SNES: Japan (CRC32 45ef5ac8) and USA 1.1 (c0fa0464, "Final Fantasy III").

  python3 -B tools/ff6_rom.py ROM --check                    # consume every script, list and text exactly
  python3 -B tools/ff6_rom.py ROM --tables                   # table list with addresses
  python3 -B tools/ff6_rom.py ROM --table monsters --row 1   # one record, fields named by the schema
  python3 -B tools/ff6_rom.py ROM --names items              # every name of a kind
  python3 -B tools/ff6_rom.py ROM --ai 10                    # monster script in words
  python3 -B tools/ff6_rom.py ROM --text 100                 # one dialogue
  python3 -B tools/ff6_rom.py ROM --compare OTHER            # records that differ between the versions

The version is detected from the header. Tables: schemas/ff6_snes.json; glyphs and commands: data/ff6_snes_*.json.
Evidence for every format is in docs/games/ff6-snes.md. Read-only; prints short records only.
"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)
AI_LENGTH = (4, 2, 4, 3, 4, 4, 4, 2, 3, 4, 4, 3, 4, 1, 1, 1)                  # F0 to FF, C2/1DAA
SMALL = {**{0x80 + i: chr(65 + i) for i in range(26)}, **{0x9A + i: chr(97 + i) for i in range(26)}, **{0xB4 + i: chr(48 + i) for i in range(10)},
         **dict(zip(range(0xBE, 0xD8), ('!', '?', '/', ':', '\u201d', "'", '-', '.', ',', '...', ';', '#', '+', '(', ')', '%', '~', '*', '@', '\u266a', '=', '\u201c', '\u2191', '\u2192', '\u2199', '\u00d7'))), 0xFE: ' ', 0xFF: ' '}
KINDS = {'monsters': ['monster_names'], 'monster_attacks': ['monster_attack_names'], 'items': ['item_names'], 'magic': ['spell_names', 'esper_names', 'attack_names'],
         'espers': ['esper_names'], 'esper_attacks': ['esper_attack_names'], 'commands': ['command_names'], 'characters': ['character_names'], 'dances': ['dance_names'],
         'bushido': ['bushido_names'], 'rare_items': ['rare_item_names']}
# text behind a table of offsets: (offsets, start of the text, entries) for Japan and the USA
LISTS = {'places': ((0x268400, 0x2684C0, 73), (0x268400, 0x0EF100, 73)), 'item_info': ((0x186E00, 0x2D6400, 256), (0x2D7AA0, 0x2D6400, 256)),
         'battle_dialogue': ((0x0FE000, 0x0F0000, 256), (0x0FDFE0, 0x0F0000, 256)), 'battle_messages': ((0x0F3940, 0x110000, 256), (0x11F7A0, 0x110000, 256)),
         'battle_scenes': ((0x10FC00, 0x100000, 256), (0x10D000, 0x100000, 256)), 'spell_info': ((0x26F690, 0x18C9A0, 54), (0x18CF80, 0x18C9A0, 54)),
         'bushido_info': ((0x0FFFAE, 0x0FFD00, 8), (0x0FFFAE, 0x0FFD00, 8)), 'blitz_info': ((0x0FFF9E, 0x0FFC00, 8), (0x0FFF9E, 0x0FFC00, 8)),
         'esper_info': ((0x0FFE40, 0x18CDA0, 27), (0x0FFE40, 0x0F3940, 27)), 'esper_bonus': ((0x0FFF6E, 0x10F600, 17), (0x2DFFD0, 0x2DFE00, 17)),
         'lore_info': ((0x0FFF3E, 0x2DFE00, 24), (0x2D7A70, 0x2D77A0, 24)), 'rare_item_info': ((0x0EFB60, 0x0EFC90, 30), (0x0EFB60, 0x0EFCB0, 20))}


def data(name):
    with open(os.path.join(TOP, name), encoding='utf-8') as f:
        return json.load(f)


class Rom:
    DIALOGUES = 3084

    def __init__(self, path, b=None):
        """``b``: an image already in memory, taken as it is."""
        if b is None:
            with open(path, 'rb') as f: b = f.read()
        if len(b) % 0x8000 == 0x200: b = b[0x200:]                           # a copier's header
        name = b[0xFFC0:0xFFD5].rstrip()
        if name not in (b'FINAL FANTASY 6', b'FINAL FANTASY 3'): raise ValueError('not an FF6 cartridge')
        self.open(b, 'usa' if name[-1:] == b'3' else 'japan')

    def open(self, b, edition):
        """``edition``: whose offsets the image has. A disc read as a cartridge has those of Japan (ff6_psx.py)."""
        self.b = b; self.edition = edition; self.usa = edition == 'usa'; self.gba = False
        self.schema = data('schemas/ff6_snes.json'); self.tables = self.schema['tables']

    @classmethod
    def over(cls, other):
        """Another reader over an image that is already open."""
        r = cls.__new__(cls); r.open(other.b, other.edition); return r

    def at(self, p):
        """Where this edition keeps the data of a cartridge address. Same place on every SNES version; ff6_gba.py has a list of its own."""
        return p

    def u(self, p, n=2): return int.from_bytes(self.b[p:p + n], 'little')

    def cut(self, p, n): return self.b[p:p + n]

    # -- tables -----------------------------------------------------------------------------------
    def table(self, name):
        t = self.tables[name]; n = t['count'] if t['count'] is not None else self.u(self.at(0x2D82F4) + 2 * 415) // t['record']
        return int(t[self.edition], 16), t.get('usa_record', t['record']) if self.usa else t['record'], t.get('usa_count', n) if self.usa else n

    def where(self, name):
        """Address of a table, as the documents write it."""
        return self.tables[name][self.edition]

    def count(self, kind): return LISTS[kind][self.usa][2]

    def row(self, name, i):
        at, size, _n = self.table(name); return list(self.b[at + i * size:at + (i + 1) * size])

    # -- text -------------------------------------------------------------------------------------
    def glyph(self, page, c):
        if not hasattr(self, '_pages'): self._pages = [{int(k, 16): v for k, v in q.items()} for q in data('data/ff6_snes_j_charset.json')['pages']]
        return self._pages[page].get(c)

    def small(self, raw):
        """Names in the small font; icons are left out."""
        return ''.join(SMALL.get(c, '') if self.usa else ' ' if c == 0xFF else self.glyph(0, c) or '' for c in raw)

    def names(self, kind):
        out = []
        for name in KINDS[kind]:
            at, size, n = self.table(name); out += [' '.join(self.small(self.b[at + size * i:at + size * (i + 1)]).split()) for i in range(n)]
        return out

    def words(self, p, big=False):
        """Text up to its closing 00. ``big``: codes of the dialogue font (USA: letters from 20 and pairs from 80)."""
        b = self.b; out = ''
        while b[p]:
            c = b[p]
            if c == 1: out += '\n'
            elif c < 0x20:
                if 0x1C <= c and not self.usa: out += self.glyph(c - 0x1B, b[p + 1]) or '?'; p += 1
                elif c in ((0x11, 0x14, 0x16) if big else (2, 4, 0x0E, 0x0F)): out += '<%02x %02x>' % (c, b[p + 1]); p += 1
                elif big and 2 <= c < 0x10: out += '<%s>' % self.names('characters')[c - 2]
                else: out += '<%02x>' % c
            elif big and self.usa:
                out += self.letter(c) if c < 0x80 else ''.join(self.letter(x) for x in self.cut(0xDFA0 + 2 * (c & 0x7F), 2))          # C0/8466
            elif self.usa: out += SMALL.get(c, '<%02x>' % c)
            elif big and 0xD8 <= c < 0xF0: out += self.words(self.u(0x8BB0 + 2 * (c - 0xD8)), True)[0]                               # C0/83CD
            elif big and 0xF0 <= c < 0xFF: out += '<%s>' % self.names('characters')[c - 0xF0]
            elif c == 0xFF: out += ' '
            else: out += self.glyph(0, c) or '<%02x>' % c
            p += 1
        return out, p + 1

    @staticmethod
    def letter(c): return ' ' if c == 0x7F else SMALL.get(c + 0x60, '<%02x>' % c)

    def dialogue_at(self, i):
        """The word before the table is the first entry of the second bank (C0/7FBF)."""
        return (0xD0000 if i < self.u(0xCE600) else 0xE0000) + self.u(0xCE602 + 2 * i)

    def dialogue(self, i): return self.words(self.dialogue_at(i), True)[0]

    def text(self, kind, i):
        at, base, _n = LISTS[kind][self.usa]
        return self.words(base + self.u(at + 2 * i), kind == 'places')[0]

    # -- monster scripts --------------------------------------------------------------------------
    def ai_at(self, i): return self.at(0xF8700) + self.u(self.at(0xF8400) + 2 * i)

    def ai_bytes(self, p):
        """[(offset, bytes)] and the end offset: two parts, each closed by FF."""
        out = []; parts = 0
        while parts < 2:
            c = self.b[p]; n = AI_LENGTH[c - 0xF0] if c >= 0xF0 else 1; out.append((p, self.b[p:p + n])); p += n; parts += c == 0xFF
        return out, p

    def ai(self, i):
        """[(offset, bytes, words)]; a line before the reactions marks the second part."""
        if not hasattr(self, '_ai'): self._ai = AiWords(self)
        out = []; depth = 0
        for p, raw in self.ai_bytes(self.ai_at(i))[0]:
            if raw[0] == 0xFE: depth = 0
            out.append((p, raw, '  ' * depth + self._ai.line(raw)))
            if raw[0] == 0xFC: depth = 1
        return out


class AiWords:
    def __init__(self, rom):
        self.rom = rom; self.d = data('data/ff6_snes_ai_commands.json')
        self.name = {k: rom.names(n) for k, n in (('action', 'magic'), ('command', 'commands'), ('item', 'items'), ('character', 'characters'), ('monster', 'monsters'))}

    def target(self, c):
        n = self.name['character']; return self.d['targets'].get('%02X' % c) or ('monster %d' % (c - 0x2F) if 0x30 <= c < 0x36 else n[c] if c < 14 else 'target %02X' % c)

    def value(self, kind, raw, k):
        """(words, bytes used)"""
        c = raw[k] if k < len(raw) else 0; w = c | raw[k + 1] << 8 if k + 1 < len(raw) else c; bits = self.rom.schema['bitsets']
        some = lambda names: ', '.join(x or 'bit %d' % i for i, x in enumerate(names) if c >> i & 1) or 'nothing'
        if kind in ('action', 'command', 'item'):
            if c == 0xFE and kind == 'action': return 'nothing', 1
            if c == 0xFF and kind == 'item': return 'nothing', 1
            n = self.name[kind]; return (n[c] if c < len(n) and n[c] else '%s %d' % (kind, c)), 1
        if kind == 'target': return self.target(c), 1
        if kind == 'word': return str(w), 2
        if kind == 'formation': return str(w & 0x7FFF), 2
        if kind == 'dialogue': return '%d "%s"' % (w, ' / '.join(self.rom.text('battle_dialogue', w).split('\n')) if w < 256 else ''), 2
        if kind == 'hp': return str(c * 128), 1
        if kind == 'element': return some(bits['element']), 1
        if kind == 'status': return (bits['status_%d' % (c // 8 + 1)][c % 8] if c < 32 else 'status %d' % c), 1
        if kind == 'monsters': return (' '.join(str(i + 1) for i in range(8) if c >> i & 1) or 'itself'), 1
        if kind == 'appear': return self.d['appear'][c] if c < 6 else 'state %d' % c, 1
        if kind == 'itemuse': return 'throws' if c else 'uses', 1
        if kind == 'change': return ('- %d' if c & 0xC0 == 0xC0 else '+ %d' if c & 0x80 else '= %d') % (c & 0x3F), 1
        if kind == 'bitop': return ('flips', 'sets', 'clears')[c] if c < 3 else 'op %d' % c, 1
        if kind == 'count': return ('at least %d characters stand' if not c else 'at most %d monsters stand') % raw[k + 1], 2
        if kind == 'special':
            t = self.d['special'][c] if c < 14 else 'special %d' % c; a = raw[k + 1]
            return t.replace('{t}', self.target(a)).replace('{s}', bits['status_%d' % (a // 8 + 1)][a % 8] if a < 32 else 'status %d' % a), 2
        if kind == 'condition':
            t = self.d['conditions'].get('%02X' % c); return (self.fill(t[0], t[1], raw, k + 1) if t else 'never (condition %02X)' % c), 3
        return str(c), 1

    def fill(self, text, kinds, raw, k):
        out = []
        for kind in kinds.split():
            v, n = self.value(kind, raw, k); out.append(v); k += n
        return text.format(*out)

    def line(self, raw):
        if raw[0] < 0xF0: return 'does ' + self.value('action', raw, 0)[0]
        t = self.d['commands']['%02X' % raw[0]]; return self.fill(t[1], t[2], raw, 1)


def exact(offs, walk):
    """How many distinct entries end exactly where the next begins."""
    u = sorted(set(offs)); return sum(walk(a) == z for a, z in zip(u, u[1:])), len(u) - 1


def check(r):
    res = {'monster scripts': exact([r.ai_at(i) for i in range(384)], lambda p: r.ai_bytes(p)[1])}
    n = 3084; q = [r.dialogue_at(i) for i in range(n)]
    ends = [r.words(p, True)[1] for p in q]; res['dialogues ending at, or shared with, the next'] = (sum(e == z or e == f for e, z, f in zip(ends, q[1:], ends[1:])), n - 1)
    for kind, v in LISTS.items():
        at, base, n = v[r.usa]
        o = [base + r.u(at + 2 * i) for i in range(n)]; res['text: ' + kind.replace('_', ' ')] = exact(o, lambda p: r.words(p, kind == 'places')[1])
    return res


def compare(a, b):
    out = {}
    for name, t in a.tables.items():
        if 'usa_record' in t or t.get('text'): continue
        n = a.table(name)[2]; out[name] = (n, [i for i in range(n) if a.row(name, i) != b.row(name, i)])
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--check', action='store_true'); A.add_argument('--tables', action='store_true')
    A.add_argument('--table'); A.add_argument('--names', choices=sorted(KINDS)); A.add_argument('--row', type=int, default=0); A.add_argument('--compare', metavar='ROM')
    A.add_argument('--ai', type=int); A.add_argument('--text', type=int); A.add_argument('--list', choices=sorted(LISTS))
    a = A.parse_args(); r = Rom(a.rom)
    if a.check:
        for k, (x, n) in check(r).items(): print('%-56s %d / %d' % (k, x, n))
    if a.tables:
        for n, t in r.tables.items(): print('%-24s 0x%06X  %3d bytes x %-4s %s' % ((n,) + r.table(n) + (t['what'],)))
    if a.table:
        v = r.row(a.table, a.row); print(' '.join('%02x' % x for x in v))
        for f in r.tables[a.table].get('fields', ()):
            x = v[f['at']:f['at'] + f['width']]; print('  +%02x %-46s %s' % (f['at'], f['name'], int.from_bytes(bytes(x), 'little') if f['width'] < 4 else bytes(x).hex(' ')))
    if a.names:
        for i, x in enumerate(r.names(a.names)): print(i, x)
    if a.list:
        for i in range(LISTS[a.list][r.usa][2]): print(i, r.text(a.list, i).replace('\n', ' / '))
    if a.ai is not None:
        for p, raw, words in r.ai(a.ai): print('%06x  %-12s %s' % (p, raw.hex(' '), words))
    if a.text is not None: print(r.dialogue(a.text))
    if a.compare:
        for k, (n, bad) in compare(r, Rom(a.compare)).items(): print('%-24s %4d of %4d differ  %s' % (k, len(bad), n, bad[:16]))


if __name__ == '__main__':
    try: main()
    except BrokenPipeError: sys.stderr.close()
