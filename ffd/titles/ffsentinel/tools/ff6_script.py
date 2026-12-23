#!/usr/bin/env python3
"""FF6 for SNES: events, people, triggers, exits, chests and encounters of the maps, in words.

  python3 -B tools/ff6_script.py ROM --map 20                # what is on a map
  python3 -B tools/ff6_script.py ROM --event CA/0000         # one event script, up to its return
  python3 -B tools/ff6_script.py ROM --check                 # follow every script from its callers

Commands: data/ff6_snes_event_commands.json; evidence: docs/games/ff6-snes.md. Read-only; prints short records only.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff6_rom import Rom, data

EVENTS = 0xA0000, 0xCE600                                                   # CA/0000 to the dialogue table
ENTRIES = (0xA0003, 0xA0008, 0xA000C, 0xA0010, 0xA0014, 0xA0018, 0xA002E, 0xA0034, 0xA0039, 0xA0040)      # started by code: new game (C0/BDC8), chests (C0/4CAC), battle, menu
WORLD_ENTRIES = ((0xA0059, 'foot'), *((a, 'vehicle') for a in (0xA004F, 0xA0068, 0xA007F, 0xA0088, 0xA008F, 0xA0096)))         # EE/B269 to EE/B27D
MAPS = 415
GOTO = 0x127, 0x176                                                           # flags no script sets: world scripts use them for a plain jump
FACING = ('up', 'right', 'down', 'left')


class Script:
    CASES = 0x3FFFF                                                          # address bits of a jump table (command BE); the case number stands above

    def __init__(self, rom):
        self.rom = rom; self.maps = getattr(rom, 'MAPS', MAPS); self.end = getattr(rom, 'EVENTS_END', EVENTS[1]); self.d = data('data/ff6_snes_event_commands.json')
        self.n = {k: rom.names(k) for k in ('characters', 'items', 'espers')}
        self.places = [rom.text('places', i) for i in range(getattr(rom, 'PLACES', 73))]

    # -- lists of a map ---------------------------------------------------------------------------
    def _list(self, at, i, size, base=None):
        base = at if base is None else base; a, z = self.rom.u(at + 2 * i), self.rom.u(at + 2 * i + 2)
        return [(base + p, self.rom.b[base + p:base + p + size]) for p in range(a, z, size)]

    def triggers(self, m):
        return [{'x': r[0], 'y': r[1], 'event': 0xA0000 + int.from_bytes(r[2:5], 'little')} for _p, r in self._list(self.rom.at(0x40000), m, 5)]

    def npcs(self, m): return [self.person(r) for _p, r in self._list(self.rom.at(0x41A10), m, 9)]

    def person(self, r):
        w = r[2] | r[3] << 8; special = r[4] & 0x80 and not r[7] & 0xC0           # bytes 0-1 then name pictures of its own (C0/547E)
        return {'event': None if special else 0xA0000 + (r[0] | r[1] << 8 | (r[2] & 3) << 16), 'palette': r[2] >> 2 & 7, 'fixed_scroll': r[2] >> 5 & 1, 'flag': w >> 6, 'x': r[4] & 0x7F, 'layer_bit': r[4] >> 7,
                'y': r[5] & 0x3F, 'speed': r[5] >> 6, 'picture': r[6], 'moves': r[7] & 15, 'layer': r[8] >> 3 & 3, 'ride': r[7] >> 6, 'facing': r[8] & 3, 'animation': r[8] >> 5, 'raw': r}

    def exits(self, m):
        out = []
        for size, at in ((6, 0x1FBB00), (7, 0x2DF480)):
            for _p, r in self._list(self.rom.at(at), m, size):
                n = r[2] if size == 7 else 0; w = r[size - 4] | r[size - 3] << 8
                out.append({'x': r[0], 'y': r[1], 'wide': 1 + (n if n < 128 else 0), 'high': 1 + (n & 127 if n > 127 else 0), 'map': w & 0x1FF, 'to_x': r[-2], 'to_y': r[-1], 'facing': w >> 12 & 3,
                            'sets_way_back': w >> 9 & 1, 'shows_name': w >> 11 & 1, 'flags': w >> 9})
        return out

    def chests(self, m):
        out = []
        for _p, r in self._list(self.rom.at(0x2D82F4), m, 5, self.rom.at(0x2D8634)):
            w = r[2] | r[3] << 8; kind = 'gil' if w & 0x8000 else 'item' if w & 0x4000 else 'battle' if w & 0x2000 else 'empty'
            out.append({'x': r[0], 'y': r[1], 'flag': w & 0x1FF, 'kind': kind, 'value': r[4] * 100 if kind == 'gil' else r[4],
                        'words': '%d gil' % (r[4] * 100) if kind == 'gil' else self.n['items'][r[4]] if kind == 'item' else 'battle %d' % r[4] if kind == 'battle' else 'nothing'})
        return out

    def header(self, m): return self.rom.cut(self.rom.at(0x2D8F00) + 33 * m, 33)

    def place(self, m): n = self.header(m)[0]; return self.places[n].replace('\n', ' ') if n < len(self.places) else ''

    def start_event(self, m): return 0xA0000 + self.rom.u(self.rom.at(0x11FA00) + 3 * m, 3) if m < self.maps else None

    # -- event scripts ----------------------------------------------------------------------------
    def length(self, p, mode='field'):
        b = self.rom.b; c = b[p]
        if mode == 'field':
            if c < 0x35: return 2 + (b[p + 1] & 0x7F)
            if c == 0xFF: return 1
            t = self.d['field'].get('%02X' % c)
            if not t: raise ValueError('unused command %02X at %06X' % (c, p))
            if t[0]: return t[0]
            if c in (0x73, 0x74): return 5 + b[p + 3] * b[p + 4]
            if c == 0xBE: return 2 + 3 * b[p + 1]
            return 1 + 3 * self.choices                                      # B6: one address for each choice of the dialogue before
        t = self.d[mode].get('%02X' % c)
        if mode == 'vehicle' and c < 0x80: return 2
        if 0x80 <= c < 0xC0 and (mode == 'vehicle' or c >= 0xAC): return 4 + 2 * ((c & 7) + 1)
        if mode == 'foot' and c < 0xAC: return 1
        if not t: raise ValueError('unused %s command %02X at %06X' % (mode, c, p))
        return t[0]

    def world(self, raw, following):
        """Mode after a map change: scripts go on in the world map's own language for maps 0 to 2."""
        m = raw[1] | (raw[2] & 1) << 8
        if m >= 0x1FE: return 'foot' if self.like_foot(following) else 'field'       # the map before can be a world map
        return 'field' if m > 2 else 'vehicle' if raw[5] & 3 else 'foot'

    def like_foot(self, p):
        for _ in range(40):
            c = self.rom.b[p]
            if 0xFD <= c < 0xFF: return False
            n = self.length(p, 'foot')
            if self.ends(self.rom.b[p:p + n], 'foot'): return True
            if any(not EVENTS[0] <= t < self.end for t in self.targets(self.rom.b[p:p + n], 'foot')): return False
            p += n
        return False

    def steps(self, p, mode='field', limit=4000):
        """[(offset, bytes, mode)] up to a return, following no jump."""
        out = []; self.choices = 2
        while len(out) < limit:
            c = self.rom.b[p]; n = self.length(p, mode); raw = self.rom.b[p:p + n]; out.append((p, raw, mode)); p += n
            if self.ends(raw, mode): break
            if mode == 'field':
                if c in (0x48, 0x4B): self.choices = self.count(raw) or self.choices
                if c in (0x6A, 0x6B): mode = self.world(raw, p)
            elif c in (0xD2, 0xD3): mode = self.world(raw, p)
        return out

    def ends(self, raw, mode):
        c = raw[0]
        if mode == 'field': return c >= 0xFE                                  # FF: no command, the script stands still
        return c == 0xFF or c in (0x80, 0xB0) and len(raw) == 6 and raw[1] | raw[2] << 8 in GOTO

    def count(self, raw):
        """Choices in a dialogue: codes 15."""
        return self.rom.dialogue((raw[1] | raw[2] << 8) & 0x1FFF).count('<15>')

    def targets(self, raw, mode='field'):
        """Addresses that a command can go to."""
        c = raw[0]; a = lambda k: 0xA0000 + int.from_bytes(raw[k:k + 3], 'little')
        if mode == 'field':
            if c < 0x35:
                return [a(k + 1) for k, x in self.object_steps(raw) if x[0] == 0xF9]
            if c in (0xB2, 0xBD): return [a(1)]
            if c in (0xB3, 0xB7): return [a(2)]
            if c == 0x7A: return [a(2)]
            if 0xC0 <= c < 0xD0: return [a(len(raw) - 3)]
            if c == 0xB6: return [a(k) for k in range(1, len(raw), 3)]
            if c == 0xBE: return [0xA0000 + (int.from_bytes(raw[k:k + 3], 'little') & self.CASES) for k in range(2, len(raw), 3)]
            return []
        if 0x80 <= c < 0xC0 and (mode == 'vehicle' or c >= 0xAC): return [a(len(raw) - 3)]
        if mode == 'foot' and c == 0xD4: return [a(1)]
        if mode == 'foot' and c == 0xD5: return [a(2)]
        return []

    def object_steps(self, raw):
        """[(offset, bytes)] of a script for one object."""
        k = 2; out = []
        while k < len(raw):
            c = raw[k]; t = self.d['object'].get('%02X' % c); n = 1 if c < 0xC6 else t[0] if t else 1; out.append((k, raw[k:k + n])); k += n
        return out

    def walk(self, entries=None):
        """Every command that can be reached: {offset: (length, mode)}, and the troubles met."""
        todo = list(self.entries() if entries is None else entries); seen = {}; bad = []
        while todo:
            p, mode = todo.pop(); self.choices = 2
            while p not in seen:
                try: n = self.length(p, mode)
                except (ValueError, IndexError) as e: bad.append(str(e)); break
                raw = self.rom.b[p:p + n]; c = raw[0]; seen[p] = n, mode; todo += [(t, mode) for t in self.targets(raw, mode)]; p += n
                if self.ends(raw, mode): break
                if mode == 'field':
                    if c in (0x48, 0x4B): self.choices = self.count(raw) or self.choices
                    if c in (0x6A, 0x6B): mode = self.world(raw, p)
                elif c in (0xD2, 0xD3): mode = self.world(raw, p)
        return seen, bad

    def entries(self):
        """{(offset, mode)}: triggers of the three world maps start in the language of the world map (EE/2166)."""
        out = {(e, 'field') for e in ENTRIES} | set(WORLD_ENTRIES)
        for m in range(self.maps):
            out |= {(t['event'], 'field' if m > 2 else 'foot') for t in self.triggers(m)}
            out |= {(n['event'], 'field') for n in self.npcs(m) if n['event'] is not None} | {(self.start_event(m), 'field')}
        return sorted(out)

    # -- words ------------------------------------------------------------------------------------
    def obj(self, c):
        n = self.n['characters']; return n[c] if c < 16 and n[c] else 'person %d' % (c - 0x10) if 0x10 <= c < 0x30 else 'the camera' if c == 0x30 else 'party member %d' % (c - 0x30) if c < 0x35 else 'nobody' if c == 0xFF else 'object %d' % c

    def map_name(self, m): return 'the map before' if m >= 0x1FE else 'map %d%s' % (m, ' (%s)' % self.place(m) if m < self.maps and self.place(m) else '')

    def value(self, kind, raw, k, mode='field'):
        w = lambda q: int.from_bytes(raw[q:q + 2], 'little'); c = raw[k] if k < len(raw) else 0
        if kind == 'obj': return self.obj(c), 1
        if kind == 'word': return str(w(k)), 2
        if kind == 'bigitem': return self.n['items'][w(k)] if w(k) < len(self.n['items']) else str(w(k)), 2
        if kind == 'hex': return '%04X' % w(k), 2
        if kind == 'signed': return str(c - 256 if c > 127 else c), 1
        if kind == 'item': return self.n['items'][c], 1
        if kind == 'esper': return self.n['espers'][c - 54] if 54 <= c < 54 + len(self.n['espers']) else str(c), 1
        if kind == 'name': n = self.n['characters']; return n[c] if c < len(n) else 'name %d' % c, 1
        if kind == 'event': return 'CA+%05X' % int.from_bytes(raw[k:k + 3], 'little'), 3
        if kind == 'song': return '%d%s' % (c & 0x7F, ' where it stopped' if c & 0x80 else ''), 1
        if kind == 'ride': return ('nothing', 'a Chocobo', 'Magitek armour', 'a raft')[c >> 5 & 3], 1
        if kind == 'heal': v = c & 0x7F; return 'restored' if v == 0x7F else ('- %d' if c & 0x80 else '+ %d') % (2 ** v if v < 14 else v), 1
        if kind == 'dialogue': v = w(k); return '%d "%s"%s' % (v & 0x1FFF, ' / '.join(self.rom.dialogue(v & 0x1FFF).split('\n'))[:200], ''.join(t for q, t in ((0x4000, ', text only'), (0x8000, ', at the bottom')) if v & q)), 2
        if kind in ('map', 'mapword'):
            v = w(k); t = self.map_name(v & 0x1FF)
            return (t if kind == 'mapword' else '%s at %d, %d, facing %s%s' % (t, raw[k + 2], raw[k + 3], FACING[v >> 12 & 3], ('', ', on an airship', ', on a Chocobo', '')[raw[k + 4] & 3] if v & 0x1FF < 3 else '')), len(raw) - k
        if kind == 'patch': return 'layer %d, %d, %d (%d x %d)' % ((raw[k + 1] >> 6) + 1, c, raw[k + 1] & 63, raw[k + 2], raw[k + 3]), len(raw) - k
        if kind == 'timer': return '%d: %d frames, flags %02X, then CA+%05X' % (raw[5] >> 2 & 3, w(k), raw[5], int.from_bytes(raw[3:6], 'little') & 0x3FFFF), 5
        if kind == 'choice': return ', '.join('%d: CA+%05X' % (i + 1, int.from_bytes(raw[1 + 3 * i:4 + 3 * i], 'little')) for i in range((len(raw) - 1) // 3)), len(raw)
        if kind == 'cases':
            t = [int.from_bytes(raw[2 + 3 * i:5 + 3 * i], 'little') for i in range(raw[1])]; return ', '.join('%d: CA+%05X' % (v >> 20, v & self.CASES) for v in t), len(raw)
        if kind.startswith('flags'):
            n = int(kind[5:]); return ', '.join('%03X %s' % (v & 0x7FFF, 'on' if v & 0x8000 else 'off') for v in (w(k + 2 * i) for i in range(n))), 2 * n
        if kind.startswith('flag'): return '%03X' % (int(kind[4:]) << 8 | c), 1
        return str(c), 1

    def object_word(self, raw):
        c = raw[0]
        if c < 0x80: return 'pose %d%s' % (c & 0x3F, ' mirrored' if c & 0x40 else '')
        if c < 0xA0: return 'walks %s %d' % (FACING[c & 3], (c >> 2 & 7) + 1)
        if c < 0xAC: return 'slanted step %d' % (c - 0xA0)
        if 0xC0 <= c < 0xC6: return 'speed %d' % (c - 0xC0)
        t = self.d['object'].get('%02X' % c)
        if not t: return 'unused %02X' % c
        if c == 0xF9: return t[1].format('CA+%05X' % int.from_bytes(raw[1:4], 'little'))
        if c == 0xC9: return t[1].format(self.value('ride', raw, 1)[0])
        return t[1].format(*('%02X' % x if 0xE0 < c < 0xE7 else str(x) for x in raw[1:]))

    def words(self, raw, mode='field'):
        c = raw[0]
        if mode == 'field':
            if c < 0x35: return '%s%s: %s' % (self.obj(c), ' (waits)' if raw[1] & 0x80 else '', ', '.join(self.object_word(x) for _k, x in self.object_steps(raw)))
            if c == 0xFF: return 'stands still'
            _n, text, kinds, _at = self.d['field']['%02X' % c]; out = []; k = 1
            for kind in kinds.split():
                v, n = self.value(kind, raw, k); out.append(v); k += n
            return text.format(*out)
        if mode == 'vehicle' and c < 0x80: return 'flies: buttons %02X for %d' % (c, raw[1])
        if 0x80 <= c < 0xC0 and (mode == 'vehicle' or c >= 0xAC): return 'if %s of %s, goes to %s' % ('all' if c >= 0xB8 else 'any', self.value('flags%d' % ((c & 7) + 1), raw, 1)[0], self.value('event', raw, len(raw) - 3)[0])
        if c < 0xAC: return self.object_word(raw)
        text = self.d[mode]['%02X' % c][1]
        if c in (0xD2, 0xD3): return text.format(self.value('map', raw, 1)[0])
        if c == 0xD4 and mode == 'foot': return text.format(self.value('event', raw, 1)[0])
        if c == 0xD5: return text.format(FACING[raw[1] & 3], self.value('event', raw, 2)[0])
        return text.format(int.from_bytes(raw[1:], 'little') if len(raw) < 4 else raw[1:].hex(' '))


def check(s):
    b = s.rom.b; res = {}; lists = 0; n = 0
    for at, size, base in ((0x40000, 5, 0), (0x41A10, 9, 0), (0x1FBB00, 6, 0), (0x2DF480, 7, 0), (0x2D82F4, 5, 0)):
        v = [s.rom.u(s.rom.at(at) + 2 * i) for i in range(MAPS + 1)]; n += 1; lists += all(z >= a and (z - a) % size == 0 for a, z in zip(v, v[1:]))
    res['map lists in whole records'] = lists, n
    seen, bad = s.walk(); cov = bytearray(s.end - EVENTS[0]); clash = 0
    for p, (k, _m) in seen.items():
        clash += any(cov[p - EVENTS[0]:p - EVENTS[0] + k])
        for q in range(p, p + k): cov[q - EVENTS[0]] = 1
    res['event commands reached that overlap no other'] = len(seen) - clash, len(seen)
    res['event scripts without an unknown command'] = len(s.entries()) - len(bad), len(s.entries())
    end = s.end
    while b[end - 1] == b[s.end - 1] and not cov[end - 1 - EVENTS[0]]: end -= 1
    res['bytes of the event area reached'] = sum(cov), end - EVENTS[0]
    return res, seen, bad, cov


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--map', type=int); A.add_argument('--event'); A.add_argument('--check', action='store_true')
    a = A.parse_args(); s = Script(Rom(a.rom))
    if a.map is not None:
        print('map %d %s, header %s' % (a.map, s.place(a.map), s.header(a.map).hex(' '))); print('  at the start: CA+%05X' % (s.start_event(a.map) - 0xA0000))
        for kind in ('triggers', 'npcs', 'exits', 'chests'):
            for r in getattr(s, kind)(a.map): print('  %-8s %s' % (kind, ' '.join('%s=%s' % (k, 'CA+%05X' % (v - 0xA0000) if k == 'event' and v else v) for k, v in r.items() if k != 'raw')))
    if a.event:
        bank, at = a.event.replace('+', '/').split('/')
        for p, raw, mode in s.steps((int(bank, 16) - 0xC0 << 16) + int(at, 16)): print('CA+%05X  %-26s %s' % (p - 0xA0000, raw[:8].hex(' ') + (' ...' if len(raw) > 8 else ''), s.words(raw, mode)))
    if a.check:
        res, _seen, bad, _cov = check(s)
        for k, (x, n) in res.items(): print('%-56s %d / %d' % (k, x, n))
        for t in bad[:10]: print('  ', t)


if __name__ == '__main__':
    try: main()
    except BrokenPipeError: sys.stderr.close()
