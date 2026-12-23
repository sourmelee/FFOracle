#!/usr/bin/env python3
"""Read FF6 SNES battle animations: attack records, animation scripts, battle events and monster entrances.

  python3 -B tools/ff6_snes_anim.py ROM --check
  python3 -B tools/ff6_snes_anim.py ROM --attack 0          # record of an attack and the scripts it starts
  python3 -B tools/ff6_snes_anim.py ROM --script 193        # one animation script
  python3 -B tools/ff6_snes_anim.py ROM --event 5           # one battle event (dialogue and staged scenes in battle)

Works for the Japanese and the American cartridge. Commands: data/ff6_snes_animation_commands.json (from code).
Evidence: docs/games/ff6-snes-media.md. Standard library only; reads the ROM, writes nothing.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff6_rom import Rom, data

SCRIPTS, EVENTS = 660, 33
BACK = 0x92, 0x96, 0xA0, 0xA1, 0xC1, 0xC6, 0xE2, 0xE3, 0xE5, 0xE6, 0xED     # second operand = bytes to go back


class Animation(Rom):
    def open(self, b, edition):
        super().open(b, edition); d = data('data/ff6_snes_animation_commands.json')
        self.lang = {k: {int(o['op'], 16): o for o in d[k]} for k in ('ops', 'sub', 'actor', 'event', 'entrance')}

    def start(self, i): return self.u(0x11EAD8 + 2 * i)

    SCRIPTS, AREA = SCRIPTS, (0, 0x7F8F); bank = events = 0x100000          # animation scripts and battle events live in D0, entrances in C2

    def step(self, p):
        """(length, meaning, operands, [targets], goes on) of the command at p in the bank."""
        b = self.b; at = self.bank + p; c = b[at]
        if c < 0x80: return 1, 'frame %d' % c, b'', [], True
        o = self.lang['ops'][c]; n = 1 + o['operands']; what = o['meaning']; t = o.get('table')
        if c in (0x80, 0xC7): o = self.lang['sub' if c == 0x80 else 'actor'][b[at + 1]]; what = o['meaning']; n = 2 + o['operands']; t = o.get('table')
        ops = b[at + 1:at + n]; to = []; on = c not in (0xFA, 0xFF, 0xC0)
        if t:
            q = p + n; low = 0x10000; most = ops[0] + 1 if o.get('counted') else 1 << 16      # the Advance puts the number of the last entry first
            while (len(to) < t if isinstance(t, int) else q < low and len(to) < most):
                v = self.u(self.bank + q)
                if not isinstance(t, int) and abs(v - p) > 0x1400: break           # two tables (D0/4472, D0/58D5) stop before their first target
                to.append(v); q += 2; low = min([low] + [x for x in to if x > p])
            return q - p, what, ops, to, False
        if c in (0xBF, 0xFA): to = [ops[0] | ops[1] << 8]
        if c in BACK: to = [p + 2 - ops[1]]
        if c == 0xDB: to = [p + 2 + ops[0]]
        if c == 0xD8: to = [p + 4 + ops[2]]
        if c == 0x80 and ops[0] in (0x72, 0x74, 0x7D): to = [p + 3 + ops[1]]
        return n, what, ops, to, on

    def walk(self, starts, seen=None):
        """Follow every path from the script addresses (each with a header of two bytes); returns {place: length}."""
        seen = {} if seen is None else seen; todo = []
        for s in starts: seen[s] = 2; todo.append(s + 2)
        while todo:
            p = todo.pop(); on = True
            while on and p not in seen: n, _w, _o, to, on = self.step(p); seen[p] = n; todo += to; p += n
        return seen

    def event_steps(self, i):
        """[(place, command, operands)] of battle event i (table D0/9800, reader C1/FD49)."""
        z = self.events; p = self.u(z + 0x9800 + 2 * i); out = []
        while self.b[z + p] != 0xFF: c = self.b[z + p]; n = self.lang['event'][c]['operands']; out.append((p, c, self.b[z + p + 1:z + p + 1 + n])); p += 1 + n
        return out, p + 1

    def event_scripts(self, i):
        out = []
        for _p, c, o in self.event_steps(i)[0]:
            if 3 <= c <= 12: out.append(o[1] | o[2] << 8)
            if c == 18: out += [o[k] | o[k + 1] << 8 for k in range(0, 48, 2)]
        return out

    def entrances(self):
        """Scripts (bank C2) for the 18 ways monsters come and go: by effect 0-17 when they leave (C2/E4AD) and arrive (C2/E4D1), and nine more."""
        at = 0x2E4EB if self.usa else 0x2E4AD; at2 = 0x2E5D3 if self.usa else 0x2E595
        return [self.u(at + 2 * k) for k in range(36)] + [self.u(at2 + 2 * k) for k in range(9)]

    def entrance_steps(self, p):
        """[(place, command, operands)] of a script in bank C2; FF ends it, FE ends it and leaves the monster mask alone (C2/E677)."""
        out = []
        while self.b[0x20000 + p] < 0xFE: c = self.b[0x20000 + p]; n = self.lang['entrance'][c]['operands']; out.append((p, c, self.b[0x20001 + p:0x20001 + p + n])); p += 1 + n
        return out, p + 1

    def lines(self, start):
        seen = self.walk([start]); out = ['D0/%04X  speed %d, header %s' % (start, (self.b[self.bank + start] >> 4) + 1, self.b[self.bank + start:self.bank + start + 2].hex(' '))]
        for p in sorted(q for q in seen if q != start):
            n, what, ops, to, _on = self.step(p)
            out.append('D0/%04X  %-20s %s%s' % (p, self.b[self.bank + p:self.bank + p + min(n, 7)].hex(' '), what, '  -> ' + ' '.join('%04X' % t for t in to) if to else ''))
        return out

    def check(self):
        a = self.walk({self.start(i) for i in range(self.SCRIPTS)}); res = []
        def cover(seen, lo, hi):
            c = bytearray(0x10000)
            for p, n in seen.items():
                for q in range(p, p + n): c[q] += 1
            return sum(1 for q in range(lo, hi) if c[q]), sum(1 for q in range(lo, hi) if c[q] > 1)
        lo, end = self.AREA; k, o = cover(a, lo, end); res.append(('animation scripts', self.SCRIPTS, len(a), k, end - lo, o))
        home, self.bank = self.bank, self.events; e = {}; s = set()
        for i in range(EVENTS):
            steps, _end = self.event_steps(i); s |= set(self.event_scripts(i))
            for p, _c, ops in steps: e[p] = 1 + len(ops)
            e[_end - 1] = 1
        self.walk(s, e); self.bank = home; hi = 0xCF4A; k, o = cover(e, 0x9842, hi); res.append(('battle events', EVENTS, len(e), k, hi - 0x9842, o))
        if self.gba: return res
        e = {}; s = set(); E = self.entrances(); self.bank = 0x20000
        for p in E:
            steps, end = self.entrance_steps(p); e[end - 1] = 1
            for q, c, ops in steps: e[q] = 1 + len(ops); s |= {ops[0] | ops[1] << 8} if c == 2 else set()
        self.walk(s, e); self.bank = 0x100000; lo, hi = min(e), max(p + n for p, n in e.items()); k, o = cover(e, lo, hi)
        res.append(('monster entrances (C2/%04X-%04X)' % (lo, hi - 1), len(E), len(e), k, hi - lo, o)); return res


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom')
    A.add_argument('--check', action='store_true'); A.add_argument('--attack', type=int); A.add_argument('--script', type=int); A.add_argument('--event', type=int); a = A.parse_args(); r = Animation(a.rom)
    if a.check:
        for name, n, steps, got, size, twice in r.check(): print('%s: %d, %d commands, %d of %d bytes, %d read twice' % (name, n, steps, got, size, twice))
    if a.script is not None: print('\n'.join(r.lines(r.start(a.script))))
    if a.attack is not None:
        from ff6_snes_media import Media
        m = Media(a.rom, r.b).attack_animation(a.attack); print(m)
        for k in ('sprite', 'layer_1', 'layer_3'):
            if m[k] != 0xFFFF: print('--', k); print('\n'.join(r.lines(r.start(m[k] & 0x7FFF))))
    if a.event is not None:
        for p, c, o in r.event_steps(a.event)[0]: print('D0/%04X  %02X %-12s %s' % (p, c, o[:4].hex(' '), r.lang['event'][c]['meaning']))


if __name__ == '__main__':
    main()
