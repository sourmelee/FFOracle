#!/usr/bin/env python3
"""Say in words what the events, map objects and monster scripts of the FF5 console editions do.

  python3 -B tools/ff5_script.py ROM --event 20              # one event script with its operands, texts and names
  python3 -B tools/ff5_script.py ROM --list 5                # one event list: conditions, events, dialogues
  python3 -B tools/ff5_script.py ROM --map 72                # exits, triggers, people and chests of a map
  python3 -B tools/ff5_script.py ROM --ai 10                 # one monster script (Advance bosses: 512 + n)
  python3 -B tools/ff5_script.py ROM --check                 # read every list, object and script

ROM: FF5 for SNES (Japan or RPGe), Final Fantasy V Advance (USA), or the Anthology disc (.chd).
Formats and evidence: docs/games/ff5-snes.md, ff5-snes-media.md, ff5-gba.md, ff5-gba-media.md. Read-only.
"""
import argparse, re, struct

from ff5_rom import Rom, ai_script, data

SIZE = {0xF2: 3, 0xF3: 2, 0xF4: 2, 0xF5: 4, 0xF6: 1, 0xF7: 2, 0xF8: 4, 0xF9: 5, 0xFA: 4, 0xFB: 2, 0xFC: 2, 0xFD: 2, 0xFE: 2}
FACING = ('up', 'right', 'down', 'left')
# SNES code -> what its operand points at. Advance codes name their SNES counterpart in data/ff5_gba_event_opcodes.json.
POINTS = {0xA1: 'shops', 0xAA: 'items', 0xAB: 'items', 0xAC: 'magic', 0xBD: 'event_battles', 0xE2: 'event_battles', 0xC6: 'jobs', 0xC8: 'dialogue', 0xF0: 'dialogue',
          0xCD: 'event', 0xE0: 'map', 0xE1: 'map', 0xE3: 'map', 0xB4: 'song'}
SELECT = {0x0D: 'itself', 0x0E: 'every other enemy', 0x0F: 'every enemy', 0x10: 'the other enemies', 0x11: 'the enemies', 0x12: 'every member in front', 0x13: 'every member in the back',
          0x14: 'the front row', 0x15: 'the back row', 0x16: 'members with bit 0x08', 0x17: 'members without bit 0x08', 0x18: 'members with bit 0x08', 0x19: 'members without bit 0x08',
          0x1A: 'every KO member', 0x1B: 'KO members', 0x1C: 'every enemy with Reflect', 0x1D: 'enemies with Reflect', 0x1E: 'every enemy with status 4 bit 0x02',
          0x1F: 'enemies with status 4 bit 0x02', 0x20: 'every enemy below half HP', 0x21: 'enemies below half HP', 0x22: 'members with Reflect', 0x23: 'every member present',
          0x24: 'the members present', 0x25: 'everyone in reach', 0x26: 'anyone in reach', 0x27: 'the same target as before', 0x2D: 'whoever acted last against it',
          0x2E: 'members chosen by battle flag byte 3'}


def selector(n):
    if n < 5: return 'character %d' % n
    if n < 0x0D: return 'enemy slot %d' % (n - 4)
    if 0x28 <= n < 0x2D: return 'character %d if reachable' % (n - 0x28)
    if 0x2F <= n < 0x33: return 'character %d if KO' % (n - 0x2F)
    return SELECT.get(n, 'selector %02X' % n)


class Script:
    """Works on a ``Rom``, ``Advance`` or ``Anthology`` object."""

    def __init__(self, rom):
        self.r = rom; self.n = {}; ops = data('data/ff5_%s_event_opcodes.json' % ('gba' if rom.gba else 'snes'))['ops']
        self.ops = {int(o['op'], 16): o for o in ops}
        self.maps = 547 if rom.gba else 512; self.lists = 1152 if rom.gba else 922
        self.events = len(rom.event_offsets()) + 1 if rom.gba else 1940                    # Advance scripts count from 1

    def name(self, kind, i):
        """Name of an item, spell, monster, ... or '' (Advance monster ids from 512 are the bosses)."""
        if kind == 'monsters': return self.r.monster_name(i)
        if kind not in self.n:
            try: self.n[kind] = self.r.names(kind)
            except KeyError: self.n[kind] = []
        return self.n[kind][i] if 0 <= i < len(self.n[kind]) else ''

    def ability(self, i):
        """Ability ids: below 128 a command, from 128 a passive ability."""
        return self.name('passives', i - 128) if i >= 128 else self.name('commands', i)

    def place(self, m):
        if m < 5: return ('World 1', 'World 2', 'World 3', 'Sea floor, world 2', 'Sea floor, world 3')[m]
        if self.r.gba: return self.name('places', m)
        k = self.r.b[0xE9C00 + 26 * m + 2]; return self.name('places', k) if k else ''

    # -- event lists ------------------------------------------------------------------------------
    SQUARES = {False: (0x18E080, 703), True: (0x3BAA9C, 815)}                 # the lists of squares, SNES (C0/0674 to 046A) and Advance

    def list_at(self, i, square=False):
        if square:
            at = self.SQUARES[self.r.gba][0]; return at + self.r.u(at + 2 * i), at + self.r.u(at + 2 * i + 2)
        at = 0x3BE268 if self.r.gba else 0xE0000; a = at + self.r.u(at + 2 * i)
        return a, 0x3C08D2 if self.r.gba and i + 1 == self.lists else at + self.r.u(at + 2 * i + 2)

    def lists_of(self, q):
        """`event_list` of a person or a square of `objects`: people and squares have a table of lists each. What none is (the last map's end) has no rows."""
        square = 'square' in q; return self.event_list(q['list'], square) if q['list'] < (self.SQUARES[self.r.gba][1] if square else self.lists) else ([], [], 0)

    def event_list(self, i, square=False):
        """(rows of (conditions, event), dialogue numbers, bytes left) of a person's list, or of a square's. The Advance lists keep the numbers of the SNES scripts;
        routine 0x0A3BF4 turns them into its own with the table at 0x142C58."""
        b = self.r.b; p, z = self.list_at(i, square); rows = []; cond = []; talk = []
        while p < z:
            c = b[p]
            if c == 0xFF: rows.append((cond, self.own_event(self.r.u(p + 1)))); cond = []; p += 3
            elif c == 0xF0: talk = [self.r.u(q) for q in range(p + 1, z - 1, 2)]; p = p + 1 + 2 * len(talk); break
            elif c in SIZE: cond.append(b[p:p + SIZE[c]]); p += SIZE[c]
            else: break
        return rows, talk, z - p

    def condition(self, c):
        o = c[0]; w = lambda k: c[k] | c[k + 1] << 8
        if o in (0xFE, 0xFD): return 'flag %02X %s' % (c[1], 'on' if o == 0xFE else 'off')
        if o in (0xFC, 0xFB): return 'flag 1%02X %s' % (c[1], 'on' if o == 0xFC else 'off')
        if o in (0xF4, 0xF3): return 'flag 2%02X %s' % (c[1], 'on' if o == 0xF4 else 'off')
        if o in (0xFA, 0xF9): return 'byte %04X %s %d' % (0x500 + (w(1) & 0x3FFF), ('=', '>=', '<', '?')[c[2] >> 6], c[3] if o == 0xFA else w(3))
        if o in (0xF8, 0xF5): return 'byte %04X %s bits %02X' % (0x500 + w(1), 'has one of' if o == 0xF8 else 'has none of', c[3])
        if o == 0xF7: return 'player faces ' + FACING[c[1] & 3]
        if o == 0xF6: return 'button A'
        if o == 0xF2: v = w(1); return 'sets %s %d' % ('spell' if v & 0x100 else 'job', v & 0xFF)
        return c.hex(' ')

    # -- maps -------------------------------------------------------------------------------------
    def objects(self, m):
        """exits, triggers, people and chests of a map, as dicts."""
        r, b, gba = self.r, self.r.b, self.r.gba; out = {'exits': [], 'triggers': [], 'people': [], 'chests': []}
        def rows(at, size):
            a, z = r.u(at + 2 * m), r.u(at + 2 * m + 2); return [b[at + k:at + k + size] for k in range(a, z, size)]
        for x, y, lo, hi in rows(0x3BCE0C if gba else 0xE2400, 4): out['triggers'].append({'x': x, 'y': y, 'list': lo | hi << 8, 'square': 1})
        if gba:
            a, z = r.u(0x13CA84 + 2 * m), r.u(0x13CA84 + 2 * m + 2)
            for k in range(a, z):
                x, y, to, _p, _f, way, tx, ty = struct.unpack_from('<BBH5B', b, 0x13CECC + 12 * k)
                cut = 255 if to < 5 else 63; out['exits'].append({'x': x, 'y': y, 'map': to, 'to_x': tx & cut, 'to_y': ty & cut, 'way': way})
        else:
            for x, y, lo, hi, tx, ty in rows(0xE36C0, 6):
                to = (lo | hi << 8) & 0x3FF; world = to < 5              # a square of a world is a whole byte, and says no way (C0/06E2)
                out['exits'].append({'x': x, 'y': y, 'map': to, 'to_x': tx if world else tx & 63, 'to_y': ty if world else ty & 63, 'way': 0 if world else tx >> 6})
        for q in rows(0x3B6514 if gba else 0xE59C0, 7):
            out['people'].append({'x': q[3] & 63, 'y': q[4] & 63, 'list': (q[0] | q[1] << 8) & 0x3FFF, 'sprite': q[2], 'movement': q[5], 'look': q[6]})
        if gba: a, z = r.u(0x141BB8 + 2 * m), r.u(0x141BB8 + 2 * m + 2); at, n = 0x142000, 8
        else:
            (a, z), at, n = b[0x113000 + m:0x113002 + m], 0x113210, 4
        for k in range(a, z):
            q = b[at + n * k:at + n * k + n]; out['chests'].append({'number': k, 'x': q[0], 'y': q[1], 'raw': q, **self.treasure(q)})
        return out

    def treasure(self, q):
        """Kind bits: 0x80 a fight first (event_battles, 64 + the low six bits); 0x20 a spell; none of the top three gil; else an item."""
        k = q[2]; v = q[3] if not self.r.gba else q[4] | q[5] << 8
        if k & 0x80: return {'what': 'items', 'id': v, 'battle': 64 + (k & 0x3F)}
        if k & 0xE0 == 0x20: return {'what': 'magic', 'id': v}
        if k & 0xE0: return {'what': 'items', 'id': v}
        return {'what': 'gil', 'id': v * 10 ** (k & 7)}

    # -- events -----------------------------------------------------------------------------------
    def own_event(self, i):
        """The number of the script that has the SNES number ``i``."""
        return self.r.u(0x142C58 + 2 * i) if self.r.gba and i < self.events - 1 else i

    def event(self, i):
        """[(offset in the script, bytes, text, [(kind, id)])]"""
        r = self.r; o = r.event_offsets()
        if not hasattr(self, '_ends'): u = sorted(set(o)); self._ends = dict(zip(u, u[1:]))
        if r.gba and not i: return []                       # numbers from 1 on
        a = o[i - 1 if r.gba else i]; out = []
        if r.gba and a not in self._ends: return out        # the seven last numbers point behind the data
        for p, c in r.event(a, self._ends.get(a)): out.append((p - a, c) + self.command(c))
        return out

    def command(self, c):
        """(text, links) of one command."""
        op = c[0]; arg = c[1:]; w = lambda k: arg[k] | arg[k + 1] << 8 if len(arg) > k + 1 else arg[k]; o = self.ops.get(op)
        if self.r.gba:
            text = o['meaning'] if o else 'code %02X' % op; s = o and o['snes']; code = int(s, 16) if s and '-' not in s else None
            if s == '0x80-0x9F': text = text.replace('actor n', 'actor %d' % (arg[0] & 0x7F))
        else:
            text = o['meaning'] if o else 'player: move or pose %02X' % op if op < 0x70 else 'actor %d: action %02X' % (op - 0x80, arg[0]) if op < 0xA0 else 'code %02X' % op; code = op
        kind = POINTS.get(code); links = []; wide = self.r.gba or code in (0xC8, 0xF0, 0xCD, 0xE0, 0xE1, 0xE3)
        if kind and arg:
            v = w(0) if wide and len(arg) > 1 else arg[0]
            if kind == 'song' and self.r.gba: v = arg[0]
            if kind == 'dialogue': v &= 0x7FFF
            if kind == 'event_battles': v &= 0xFF if self.r.gba else 0x7F
            if kind == 'map': v &= 0x3FF
            links.append((kind, v)); text = text.split(' n', 1)[0].split(' (', 1)[0]
            if kind == 'dialogue': text += ' %d  "%s"' % (v, self.said(v))
            elif kind == 'map':
                k = 3 if self.r.gba else 2; cut = 255 if v < 5 else 63; text += ' %d %s at %d,%d' % (v, self.place(v), arg[k] & cut, arg[k + 1] & cut)
            elif kind == 'event_battles': text += ' %d: %s' % (v, self.battle(v))
            else: text += ' %d %s' % (v, self.name({'magic': 'spells'}.get(kind, kind), v))
            if op == 0x72 and self.r.gba: links += [('event', w(2)), ('event', w(4))]; text += '  yes: event %d, no: event %d' % (w(2), w(4))
            if op == 0x73 and self.r.gba: links.append(('event', w(2))); text += '  yes: event %d' % w(2)
        elif code == 0xA0: text = 'dialogue %d of the event list that started this' % arg[0]
        elif code in (0xD3, 0xDA) and len(arg) > 2:
            k = len(arg) - 3 if not self.r.gba else 1
            text = 'actor %d to %d,%d' % (arg[0] & 0x7F, arg[k + 1 if not self.r.gba else 1] & 63, arg[k + 2 if not self.r.gba else 2] & 63) if code == 0xD3 else text + '  ' + arg.hex(' ')
        elif self.r.gba and op == 0x0A: text = 'actor 0: action 0x%02X' % (0x20 + arg[1] + arg[2])
        elif not self.r.gba and op == 0xD1 or self.r.gba and op in (0x65, 0xFB, 0xFC, 0xA5):
            links.append(('event', w(1) if op != 0xA5 else w(2))); text += '  ' + arg.hex(' ')
        elif arg and not (code is not None and 0x80 <= code < 0xA0) and not (self.r.gba and o and o['snes'] == '0x80-0x9F'):
            text += '  ' + arg[:12].hex(' ') + (' ... (%d bytes)' % len(arg) if len(arg) > 12 else '')
        return text.strip(), links

    def said(self, i, limit=150):
        try: s = self.r.text(i)
        except IndexError: return '?'
        for a, z in (('<c28e>', ' '), ('<c2b7>', ' / '), ('<c391>', ''), ('\n', ' ')): s = s.replace(a, z)
        s = ' '.join(re.sub('<[0-9A-Fa-f ]+>', '', s.replace('<F1>', '<name>')).split()); return s if len(s) <= limit else s[:limit - 1] + '\u2026'

    def formation(self, f):
        """Names of a formation, counted."""
        ids = self.enemies(f); n = [self.name('monsters', x) or 'monster %d' % x for x in ids]
        return ', '.join(k if n.count(k) == 1 else '%s x%d' % (k, n.count(k)) for k in dict.fromkeys(n))

    def enemies(self, f):
        """Monster ids of a formation; bosses 256 + n (Advance 512 + n)."""
        q = self.r.row('formations', f); ids = q[4:12]
        if self.r.gba: ids = [self.r.u(0x14FAA8 + 28 * f + 4 + 2 * k) for k in range(8)]
        base = (512 if self.r.gba else 256) if q[15] and q[15] & 0x20 else 0
        return [x + base for x in ids if x != 0xFF]

    def battle(self, n):
        q = self.r.row('event_battles', n if self.r.gba else n & 127); mask = 0x3FF if self.r.gba else 0x1FF; a, z = (q[0] | q[1] << 8) & mask, (q[2] | q[3] << 8) & mask; t = self.formation(a)
        return t if a == z else '%s; 1 in 4: %s' % (t, self.formation(z))

    # -- monster scripts --------------------------------------------------------------------------
    def ai(self, i):
        """[(part, kind, bytes, text, links)]; part 0 = its turn, 1 = reaction."""
        part = 0; out = []
        for kind, c in ai_script(self.r.b, self.r.ai_offsets()[i], (0xFC, 0xFD) if self.r.gba else (0xFD,))[0]:
            text, links = (self.asks(c), []) if kind == 'if' else self.does(kind, c); out.append((part, kind, c, text, links)); part += kind == 'end'
        return out

    def asks(self, c):
        t, a, b, v = c; w = b | v << 8
        return {0: 'always', 1: '%s has status byte %d bits %02X' % (selector(a), b, v), 2: '%s: HP below %d' % (selector(a), w), 3: 'own variable %d = %d' % (b, v),
                4: 'no other kind of enemy is left' if b else 'this is the last enemy', 5: 'enemies present %s mask %02X' % ('differ from' if a else 'equal', v),
                6: '%slast action: command %s, element bits %02X' % ('not: ' if a else '', self.name('commands', b) or b, v), 7: '%slast action: command %s, attack kind bits %02X' % ('not: ' if a else '', self.name('commands', b) or b, v),
                8: 'last action: magic %s' % (self.name('spells', b) or b), 9: 'last action: item %s' % (self.name('items', b) or b), 10: 'last action aimed at %s' % ('several' if v or b else 'one'),
                11: '%s: actor byte %02X = %d' % (selector(a), b, v), 12: 'battle timer at least %d' % w, 13: 'battle flag byte %d has bits %02X' % (b, v), 14: 'it was damaged',
                15: 'also when dead', 16: 'only one member can act', 17: 'last action was a summon', 18: 'no member can be reached'}.get(t, 'condition %02X' % t)

    def does(self, kind, c):
        if kind == 'end': return 'end', []
        spell = lambda x: ('nothing' if x == 0xFF else self.name('spells', x) or 'action %d' % x)
        if kind == 'action': return spell(c[0]), [('magic', c[0])]
        if kind == 'one of': return 'one of: ' + ', '.join(spell(x) for x in c[1:]), [('magic', x) for x in dict.fromkeys(c[1:]) if x != 0xFF]
        f, a, b = c[1:]
        return {0xF2: 'show, hide or replace enemies: mode %d, slots %02X' % (a, b), 0xF3: 'target: ' + selector(a), 0xF4: 'own variable %d = %d' % (a, b), 0xF5: 'nothing on screen',
                0xF6: 'battle message %d' % b, 0xF7: 'the next %d in the same turn' % a, 0xF8: 'scene effect %d, value %d' % (a, b), 0xF9: 'battle flag byte %d, bits %02X' % (a, b),
                0xFA: 'own actor byte %02X = %d' % (a, b)}.get(f, 'command %02X' % f) + ('' if 0xF2 <= f <= 0xFA else ' ' + c[2:].hex(' ')), []


def open_rom(path):
    if str(path).lower().endswith('.chd'):
        from ff5_psx import Anthology
        return Anthology(path)
    return Rom(path)


def checks(s):
    """name -> (good, total)"""
    out = {}; r = s.r
    v = [s.event_list(i) for i in range(s.lists)]; out['event lists, read to the last byte'] = sum(x[2] == 0 for x in v), len(v)
    w = [s.event_list(i, True) for i in range(s.SQUARES[r.gba][1])]; out['lists of squares, read to the last byte'] = sum(x[2] == 0 for x in w), len(w); v += w
    e = [ev for rows, _t, _l in v for _c, ev in rows]; out['events named by lists exist'] = sum(x < s.events for x in e), len(e)
    o = [s.objects(m) for m in range(s.maps - 1)]
    q = [x for m in o for k in ('triggers', 'people') for x in m[k]]; out['lists named by people and squares exist'] = sum(x['list'] < (s.SQUARES[r.gba][1] if 'square' in x else s.lists) for x in q), len(q)
    q = [x['map'] for m in o for x in m['exits']]; out['exits lead to a map'] = sum(x < s.maps + 1 for x in q), len(q)
    q = [c['number'] for m in o for c in m['chests']]; n = len(set(q)); out['chests, numbers without a gap'] = n, max(q) + 1
    n = 0; k = 0
    for i in range(s.events):
        for _p, _c, _t, links in s.event(i):
            for kind, x in links:
                k += 1; top = {'event': s.events, 'map': s.maps + 1, 'dialogue': 6009 if r.gba else 2160, 'shops': 64, 'jobs': 28, 'items': 272, 'magic': 256, 'event_battles': 148 if r.gba else 128, 'song': 290}[kind]; n += x < top
    out['operands inside their table'] = n, k
    out['monster scripts in words'] = sum(all(x[3] for x in s.ai(i)) for i in range(len(r.ai_offsets()))), len(r.ai_offsets())
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--check', action='store_true')
    for k in ('event', 'list', 'square', 'map', 'ai'): A.add_argument('--' + k, type=int)
    a = A.parse_args(); s = Script(open_rom(a.rom))
    if a.check:
        for k, (x, n) in checks(s).items(): print('%-50s %d / %d' % (k, x, n))
    if a.event is not None:
        for p, c, t, _l in s.event(a.event): print('%04X  %-24s %s' % (p, c[:8].hex(' '), t))
    if a.list is not None or a.square is not None:
        rows, talk, left = s.event_list(a.list) if a.square is None else s.event_list(a.square, True)
        for cond, ev in rows: print('%s -> event %d' % (' and '.join(map(s.condition, cond)) or 'always', ev))
        for t in talk: print('says %d "%s"' % (t, s.said(t)))
    if a.map is not None:
        print(s.place(a.map))
        for k, v in s.objects(a.map).items():
            for x in v: print(k, {q: (y.hex(' ') if isinstance(y, bytes) else y) for q, y in x.items()})
    if a.ai is not None:
        for part, kind, _c, t, _l in s.ai(a.ai): print('%-9s%s%s' % ('turn' if part == 0 else 'reaction', 'if ' if kind == 'if' else '   ', t))


if __name__ == '__main__':
    main()
