#!/usr/bin/env python3
"""Read the FF5 cartridge editions: SNES (Japan, or the RPGe translation) and Final Fantasy V Advance (USA).

  python3 -B tools/ff5_rom.py ROM --check                    # consume every script, map and text exactly
  python3 -B tools/ff5_rom.py ROM --tables                   # table list with addresses
  python3 -B tools/ff5_rom.py ROM --table monsters --row 1   # one record, fields named by the schema
  python3 -B tools/ff5_rom.py ROM --ai 10                    # AI script of a monster (GBA bosses: 512 + n)
  python3 -B tools/ff5_rom.py ROM --event 20                 # event script, one command per line
  python3 -B tools/ff5_rom.py ROM --text 100                 # one dialogue (SNES) or string (GBA)
  python3 -B tools/ff5_rom.py ROM --names items              # monsters, items, spells, jobs, commands, passives, places
  python3 -B tools/ff5_rom.py ROM --map 20                   # header, triggers, exits, NPCs (SNES)
  python3 -B tools/ff5_rom.py SNES_ROM --compare GBA_ROM     # records that differ between the editions

The edition is detected from the file. Tables: schemas/ff5_snes_gba.json; glyphs and opcodes: data/ff5_*.json.
Evidence for every format is in docs/games/ff5-snes.md and ff5-gba.md. Read-only; prints short records only.
"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)


def data(name):
    with open(os.path.join(TOP, name), encoding='utf-8') as f:
        return json.load(f)


def lzss(b, p):
    """Field compression (C3/0053): u16 size, flag bytes (bit set = literal, low bit first), 2 KiB ring from 0x7DE."""
    n = b[p] | b[p + 1] << 8; p += 2; out = bytearray(); ring = bytearray(0x800); r = 0x7DE
    while len(out) < n:
        flags = b[p]; p += 1
        for k in range(8):
            if flags >> k & 1:
                run = b[p:p + 1]; p += 1
                out += run; ring[r] = run[0]; r = r + 1 & 0x7FF
            else:
                at = b[p] | (b[p + 1] & 0xE0) << 3; size = (b[p + 1] & 0x1F) + 3; p += 2
                for i in range(size):
                    c = ring[at + i & 0x7FF]; out.append(c); ring[r] = c; r = r + 1 & 0x7FF
                    if len(out) >= n:
                        break
            if len(out) >= n:
                break
    return bytes(out), p


def ai_script(b, p, triples=(0xFD,)):
    """[(kind, bytes)] and the end offset. Two parts (turn, reaction), each: conditions FE actions FE ... FF."""
    out = []; part = 0; cond = True
    while part < 2:
        c = b[p]
        if c == 0xFF:
            out.append(('end', b[p:p + 1])); p += 1; part += 1; cond = True
        elif c == 0xFE:
            p += 1; cond = not cond
        elif cond:
            out.append(('if', b[p:p + 4])); p += 4
        elif c in triples:
            out.append(('command' if b[p + 1] >= 0xF0 else 'one of', b[p:p + 4])); p += 4
        else:
            out.append(('action', b[p:p + 1])); p += 1
    return out, p


class Rom:
    def __init__(self, path, b=None):
        """``b``: an image already in memory, taken as it is and as the SNES edition (tools/ff5_psx.py)."""
        if b is None:
            with open(path, 'rb') as f:
                b = f.read()
        else:
            path = None
        self.gba = path is not None and b[0xB2:0xB3] == b'\x96' and len(b) >= 0x800000
        if path is not None and not self.gba and len(b) % 0x8000 == 0x200:
            b = b[0x200:]
        self.rpge = path is not None and not self.gba and len(b) >= 0x280000      # the translation moved its text above 2 MiB
        self.b = b; self.schema = data('schemas/ff5_snes_gba.json'); self.tables = self.schema['tables']

    def u(self, p, n=2):
        return int.from_bytes(self.b[p:p + n], 'little')

    def table(self, name):
        t = self.tables[name]
        if not self.gba:
            return int(t['snes'], 16), t['record'], t['count'] or 0
        g = t.get('gba')
        if not g:
            raise KeyError(name + ' is not located in this edition')
        return int(g['at'], 16), g['record'], g['count'] or t['count'] or 0

    def row(self, name, i):
        """Record in SNES byte order; bytes the GBA edition does not store are None."""
        t = self.tables[name]; at, size, _n = self.table(name)
        if self.gba and i >= 512 and 'boss_at' in t['gba']:
            at = int(t['gba']['boss_at'], 16); i -= 512
        raw = self.b[at + i * size:at + (i + 1) * size]
        if not self.gba:
            return list(raw)
        out = [None] * t['record']
        for k, o in enumerate(t['gba']['order']):
            if o is not None:
                out[o] = raw[k]
        return out

    # -- AI ---------------------------------------------------------------------------------------
    def ai_offsets(self):
        if self.gba:
            n = self.u(0x241380, 4); return [0x241384 + 4 * n + self.u(0x241384 + 4 * i, 4) for i in range(n)]
        return [0x100000 + self.u(0x109C00 + 2 * i) for i in range(384)]

    def ai(self, i):
        return ai_script(self.b, self.ai_offsets()[i], (0xFC, 0xFD) if self.gba else (0xFD,))

    # -- events -----------------------------------------------------------------------------------
    def event_offsets(self):
        if self.gba:
            n = self.u(0x3C08D4, 4); return [0x3C08D8 + 4 * n + self.u(0x3C08D8 + 4 * i, 4) for i in range(n)]
        return [self.u(0x83320 + 3 * i, 3) - 0xC00000 for i in range(1940)]

    def event_length(self, p):
        b = self.b; c = b[p]
        if self.gba:
            return (b[0x144B70 + c] if c < 253 else 1) + ((b[p + 4] + 1) * (b[p + 5] + 1) if c in (0x75, 0x76) else 0)
        if not hasattr(self, 'ops'):
            self.ops = {int(o['op'], 16): o for o in data('data/ff5_snes_event_opcodes.json')['ops']}
        if c < 0xA0:
            return 1 if c < 0x80 else 2
        if c in (0xF3, 0xF4):
            return 4 + ((b[p + 3] & 15) + 1) * ((b[p + 3] >> 4) + 1)
        if c == 0xE7:                 # computed at C0/B991; entries stay readable as single codes
            return 1
        n = self.ops.get(c, {}).get('length')
        if not isinstance(n, int):
            raise ValueError('unknown opcode %02x at %06x' % (c, p))
        return n

    def meaning(self, c):
        if not hasattr(self, 'names'):
            self.names = {int(o['op'], 16): o['meaning'] or '' for o in data('data/ff5_%s_event_opcodes.json' % ('gba' if self.gba else 'snes'))['ops']}
        if not self.gba and c < 0xA0 and c not in self.names:
            return 'player: move or pose' if c < 0x70 else 'actor %d does the action' % (c - 0x80)
        return self.names.get(c, '')

    def event(self, p, end=None):
        stop = 0x77 if self.gba else 0xFF
        while end is None or p < end:
            n = self.event_length(p); yield p, self.b[p:p + n]
            if end is None and self.b[p] == stop:
                return
            p += n

    # -- text -------------------------------------------------------------------------------------
    def strings(self):
        """GBA TEXT container: offsets count from 4 bytes before the magic."""
        at = 0x36DD58
        if self.b[at:at + 4] != b'TEXT':
            raise ValueError('no TEXT container')
        n = self.u(at + 5, 3); size = self.u(at + 8, 4); o = [self.u(at + 12 + 4 * i, 4) for i in range(n)]
        return [self.b[at - 4 + a:at - 4 + z] for a, z in zip(o, o[1:] + [size + 4])]

    def text(self, i):
        if self.gba:
            if not hasattr(self, '_strings'):
                self._strings = self.strings(), {int(k, 16): v for k, v in data('data/ff5_gba_charset.json')['codes'].items()}
            s, tab = self._strings; s = s[i]; out = ''; k = 0
            while k < len(s) and s[k] != 0x0D:
                if s[k] in (0xC2, 0xC3):
                    out += '<%02x%02x>' % (s[k], s[k + 1]); k += 2
                else:
                    out += tab.get(s[k], '[%02x]' % s[k]); k += 1
            return out
        return self.dialogue(self.u(0x2013F0 + 3 * i, 3) - 0xC00000 if self.rpge else 0xA0000 + self.u(0x82220 + 2 * i))[0]

    def letters(self):
        """Glyphs of names: first page of the Japanese font, or the translation's font."""
        if not hasattr(self, '_letters'):
            q = data('data/ff5_snes_%s_charset.json' % ('rpge' if self.rpge else 'j')); q = q['codes'] if self.rpge else q['pages'][0]
            self._letters = {int(k, 16): v for k, v in q.items()}; self._letters[0xFF] = ' '
            if not self.rpge:
                for k in range(0xE3, 0xF5): self._letters.pop(k, None)               # icons
        return self._letters

    def monster_name(self, i):
        """Byte 30 of a record is the number of its name (Advance: u16; bosses 512 + n). SNES summons (368-383) hold 0 there."""
        if not hasattr(self, '_monsters'): self._monsters = self.names('monsters')
        if not self.gba: return self._monsters[i]
        at = 0x14D228 + 36 * i if i < 512 else 0x14B2A8 + 36 * (i - 512); k = self.u(at + 30); return self._monsters[k] if k < len(self._monsters) else ''

    def names(self, kind):
        """Every name of a kind (see "names" in the schema); icons and unknown glyphs are left out."""
        where = self.schema['names']['gba' if self.gba else 'rpge' if self.rpge else 'japan'][kind]
        if self.gba:
            return [' '.join(self.text(a + i).replace('<c28e>', ' ').replace('<c392>', ' ').split())
                    for a, n in (where if isinstance(where[0], list) else [where]) for i in range(n)]
        if kind == 'places':
            p, a = int(where['pointers'], 16), int(where['text'], 16); o = [self.u(p + 2 * i) for i in range(165)]
            if self.rpge: return [''.join(self.letters().get(c, '') for c in self.b[a + x:a + z]).strip() for x, z in zip(o, o[1:])]
            return [self.dialogue(a + x, a + z)[0].strip() for x, z in zip(o, o[1:])]
        return [' '.join(''.join(self.letters().get(c, '') for c in self.b[p + n * i:p + n * i + n]).split())
                for at, n, count in where for p in (int(at, 16),) for i in range(count)]

    def dialogue(self, p, end=None):
        """C0/8427: 00 end, 01 new line, 02 player name, 10-12 number/item/spell, 17 literal pair, 1E/1F kanji page,
        03-1D and CD-FE a stored word (lengths C0/8541, glyphs C0/858F, pages C0/87F7), the rest one glyph.
        The translation stores plain letters; its 17 n, 0C and 0F are pauses."""
        b = self.b
        if self.rpge:
            out = ''
            while b[p]:
                c = b[p]
                if c == 0x17: out += '<17 %02x>' % b[p + 1]; p += 1
                else: out += {1: '\n', 2: '<name>', 0x10: '<number>', 0x11: '<item>', 0x12: '<spell>'}.get(c) or self.letters().get(c, '<%02x>' % c)
                p += 1
            return out, p + 1
        if not hasattr(self, 'glyph'):
            self.glyph = [{int(k, 16): v for k, v in q.items()} for q in data('data/ff5_snes_j_charset.json')['pages']]
        g = lambda page, c: self.glyph[page].get(c, '[%d:%02x]' % (page, c)) if page < 3 else '?'
        out = ''
        while b[p] and (end is None or p < end):
            c = b[p]
            if c == 1: out += '\n'
            elif c == 2: out += '<name>'
            elif c in (0x10, 0x11, 0x12): out += ('<number>', '<item>', '<spell>')[c - 0x10]
            elif c == 0x17: out += '<17 %02x>' % b[p + 1]; p += 1
            elif c in (0x1E, 0x1F): out += g(c - 0x1D, b[p + 1]); p += 1
            elif c in (0x0C, 0x0F): out += '<%02x>' % c
            elif c < 0x20 or 0xCD <= c < 0xFF:
                k = c - 3 if c < 0x20 else c - 0xB2
                out += ''.join(g(b[0x87F7 + 8 * k + n], b[0x858F + 8 * k + n]) for n in range(b[0x8541 + k]))
            else: out += g(0, c)
            p += 1
        return out, p + 1

    # -- SNES maps --------------------------------------------------------------------------------
    def tilemaps(self):
        out = []; bank = 0xB0000; last = 0
        for i in range(324):
            v = self.u(0xB0000 + 2 * i)
            if v < last:
                bank += 0x10000
            last = v; out.append(bank + v)
        return out

    def map_lists(self, i):
        out = {}
        for name, size in (('map_triggers', 4), ('map_exits', 6), ('map_npcs', 7)):
            at = int(self.tables[name]['snes'], 16); a, z = self.u(at + 2 * i), self.u(at + 2 * i + 2)
            out[name] = [self.b[at + k:at + k + size] for k in range(a, z, size)]
        return out


def exact(offs, walk):
    """How many distinct entries end exactly where the next begins."""
    u = sorted(set(offs)); ok = 0
    for a, z in zip(u, u[1:]):
        try:
            ok += walk(a, z) == z
        except (IndexError, ValueError):
            pass
    return ok, len(u) - 1


def check(r):
    res = {}
    def ev(a, z):
        p = a
        for p, c in r.event(a, z):
            p += len(c)
        return p
    res['AI scripts'] = exact(r.ai_offsets(), lambda a, z: ai_script(r.b, a, (0xFC, 0xFD) if r.gba else (0xFD,))[1])
    res['event scripts'] = exact(r.event_offsets(), ev)
    if r.gba:
        s = r.strings(); res['strings closed by 0D'] = (sum(x.endswith(b'\r') for x in s), len(s))
        return res
    q = [r.u(0x2013F0 + 3 * i, 3) - 0xC00000 if r.rpge else 0xA0000 + r.u(0x82220 + 2 * i) for i in range(2160)]; ends = [r.dialogue(p)[1] for p in q]
    res['dialogues ending at, or shared with, the next'] = (sum(e == n or e == f for e, n, f in zip(ends, q[1:], ends[1:])), len(q) - 1)
    o = r.tilemaps(); good = 0
    for a, z in zip(o, o[1:]):       # first byte not 0: the whole layer is that one tile (C0/6B12)
        good += z == a + 1 if r.b[a] else (lambda d: len(d[0]) == 0x1000 and d[1] == z)(lzss(r.b, a))
    res['tilemaps (64 x 64, or one fill byte) ending at the next'] = (good, len(o) - 1)
    for name, at, n, size in (('tile property sets', 0xFC540, 23, 512), ('tilesets', 0xF0000, 28, 2048)):
        k = 0
        for i in range(n):
            d, e = lzss(r.b, at + r.u(at + 2 * i)); k += len(d) == size and (i == n - 1 or e == at + r.u(at + 2 * i + 2))
        res[name] = (k, n)
    k = 0
    for name, size in (('map_triggers', 4), ('map_exits', 6), ('map_npcs', 7)):
        at = int(r.tables[name]['snes'], 16); v = [r.u(at + 2 * i) for i in range(512)]
        k += all(z >= a and (z - a) % size == 0 for a, z in zip(v, v[1:]))
    res['trigger, exit and NPC lists in whole records'] = (k, 3)
    return res


def compare(r, o):
    s, g = (r, o) if o.gba else (o, r); out = {}
    for name, t in s.tables.items():
        if not t.get('gba') or not t['gba']['order'] or not t['count']:
            continue
        n = min(t['count'], max(t['gba']['count'] or t['count'], 384 if 'boss_at' in t['gba'] else 0), t['gba'].get('same', 1 << 16)); bad = []      # same: rows before the new jobs
        for i in range(n):
            k = i + 256 if i >= 256 and 'boss_at' in t['gba'] else i
            if any(y is not None and x != y for x, y in zip(s.row(name, i), g.row(name, k))):
                bad.append(i)
        out[name] = (n, bad)
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--check', action='store_true'); A.add_argument('--tables', action='store_true')
    A.add_argument('--table'); A.add_argument('--names'); A.add_argument('--row', type=int, default=0); A.add_argument('--compare', metavar='ROM')
    for k in ('ai', 'event', 'text', 'map'):
        A.add_argument('--' + k, type=int)
    a = A.parse_args(); r = Rom(a.rom)
    if a.check:
        for k, (x, n) in check(r).items():
            print('%-56s %d / %d' % (k, x, n))
    if a.tables:
        for n, t in r.tables.items():
            try:
                print('%-20s 0x%06X  %3d bytes x %-4s %s' % ((n,) + r.table(n)[:2] + (r.table(n)[2] or '?', t['what'])))
            except KeyError:
                pass
    if a.table:
        v = r.row(a.table, a.row); print(' '.join('--' if x is None else '%02x' % x for x in v))
        for f in r.tables[a.table].get('fields', ()):
            x = v[f['at']:f['at'] + f['width']]
            print('  +%02x %-46s %s' % (f['at'], f['name'], '--' if None in x else int.from_bytes(bytes(x), 'little') if f['width'] < 4 else bytes(x).hex(' ')))
    if a.names:
        for i, x in enumerate(r.names(a.names)): print(i, x)
    if a.ai is not None:
        for k, x in r.ai(a.ai)[0]:
            print('%-8s %s' % (k, x.hex(' ')))
    if a.event is not None:
        for p, x in r.event(r.event_offsets()[a.event - bool(r.gba)]):
            m = r.meaning(x[0])
            print('%06x %-24s %s' % (p, x[:8].hex(' ') + (' ...' if len(x) > 8 else ''), m or ''))
    if a.text is not None:
        print(r.text(a.text))
    if a.map is not None:
        if r.gba:
            sys.exit('--map reads the SNES edition only')
        print('header', bytes(r.row('map_headers', a.map)).hex(' '))
        for k, v in r.map_lists(a.map).items():
            print(k, len(v), '; '.join(x.hex(' ') for x in v[:12]))
    if a.compare:
        for k, (n, bad) in compare(r, Rom(a.compare)).items():
            print('%-20s %4d of %4d differ  %s' % (k, len(bad), n, bad[:16]))


if __name__ == '__main__':
    try:
        main()
    except BrokenPipeError:
        sys.stderr.close()
